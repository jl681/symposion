"""Single-user, loopback-only debate API. One process owns the live buffers."""

import asyncio
from contextlib import asynccontextmanager
from functools import cached_property
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Path as PathParam, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from symposion.paths import ROOT
from symposion.mas.config import DEFAULT_AGENTS, DEFAULT_PROVIDER, PROFILES, QUESTION, DebateConfig
from symposion.mas.memory.context_budget import memory_options
from symposion.models.client import ENDPOINTS
from symposion.mas.persistence.storage import DebateStore
from symposion.web.sessions import (
    belief_history, inspect_memory, inspect_questions, inspect_retrieval, inspect_shared_memory, inspect_turn,
    lookup, prepare, snapshot, summary,
)
from symposion.web.stream import EventBuffer, frame


class RunOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    live: bool

    @field_validator("live")
    @classmethod
    def require_model(cls, value):
        if not value:
            raise ValueError("Generation requires live=true")
        return value


class DiagnosticRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirm: bool


class NewDebate(RunOptions):
    """Start a Decentralized debate with two speakers.

    The default is three rounds of structured peer exchange with belief revision.
    Matched rounds use two structured turns per speaker without private deliberation.
    """

    name: str = Field(min_length=1, max_length=120)
    agents: list[Literal["epictetus", "epicurus", "mill"]] = list(DEFAULT_AGENTS)
    question: str = Field(default=QUESTION, min_length=1, max_length=8000)
    provider: Literal["deepseek", "openai", "minimax"] = DEFAULT_PROVIDER
    model: str | None = Field(default=None, min_length=1, max_length=128)
    matched_rounds: bool = False
    # Conditional defaults must stay out of OpenAPI client-generated requests.
    structured_arguments: bool = Field(default_factory=bool)
    peer_understanding: bool = Field(default_factory=bool)
    dialogue_acts: bool = Field(default_factory=bool)
    belief_revision: bool = Field(default_factory=bool)
    dynamic_termination: bool = False
    min_rounds: int | None = None
    max_rounds: int | None = Field(default=None, le=50)
    memory: Literal["full", "window", "recall"] = "full"
    window_size: int | None = None
    max_memory_chars: int | None = None
    memory_top_k: int | None = None

    @cached_property
    def debate_config(self) -> DebateConfig:
        options = self.model_dump(exclude={"name", "question", "agents"}, exclude_unset=True)
        return DebateConfig.for_launch(self.question, self.agents, options)

    @model_validator(mode="after")
    def check_options(self):
        # Validate at the HTTP boundary (422) and expose inferred flags to callers.
        config = self.debate_config
        self.structured_arguments = config.structured_arguments
        self.peer_understanding = config.peer_understanding
        self.dialogue_acts = config.dialogue_acts
        self.belief_revision = config.belief_revision
        return self


def create_app(path: Path, *, user_id="local", allow_live=False, allow_diagnostics=False):
    store = DebateStore(path, user_id)
    buffers = {}
    tasks = set()
    launching = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        yield
        if tasks:
            await asyncio.gather(*tasks)

    app = FastAPI(title="Symposion", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
            return Response(status_code=403)
        media = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if request.method == "POST" and media != "application/json":
            return Response(status_code=415)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    def active(key):
        return key in buffers and not buffers[key].done

    async def read_owned(fn, key, *args, **kwargs):
        try:
            return await asyncio.to_thread(fn, store, key, *args, **kwargs)
        except LookupError:
            raise HTTPException(404, "Unknown debate") from None

    async def launch(options, key=None):
        if not allow_live:
            raise HTTPException(403, "Live runs disabled on this server")
        async with launching:
            debate = None
            if key is not None:
                debate = await read_owned(lookup, key)
                if active(key) or debate.status == "completed":
                    raise HTTPException(409, "Debate already active or completed")
                if debate.config.get("live") != options.live:
                    raise HTTPException(409, "Archived scripted sessions are read-only")
            if len(tasks) >= 4:
                raise HTTPException(429, "All debate workers are busy")
            try:
                saved, execute = await asyncio.to_thread(
                    prepare, store, options, debate)
            except (OSError, ValueError, LookupError):
                raise HTTPException(409, "Check session name, corpus, model and saved configuration") from None
            buffers.pop(saved.debate_id, None)
            if len(buffers) >= 32:
                del buffers[next(k for k, v in buffers.items() if v.done)]
            buffer = buffers[saved.debate_id] = EventBuffer()
            task = asyncio.create_task(buffer.run(execute))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
            return dict(**summary(saved), events_url=f"/api/debates/{saved.debate_id}/events")

    @app.get("/api/workspace")
    async def workspace_options():
        primary = DebateConfig.for_launch(QUESTION, DEFAULT_AGENTS, {})
        defaults = dict(topology=primary.topology, belief_revision=primary.belief_revision,
                        dynamic_termination=primary.termination is not None,
                        memory=memory_options(primary.context_budget)["memory"])
        return dict(allow_live=allow_live, allow_diagnostics=allow_diagnostics, question=QUESTION,
                    agents=list(PROFILES), providers=list(ENDPOINTS), defaults=defaults)

    @app.get("/api/debates")
    async def debates():
        def catalog():
            return [summary(store.load(name)) for name in store.list_debates()]
        return [dict(**row, active=active(row["debate_id"])) for row in await asyncio.to_thread(catalog)]

    @app.post("/api/debates", status_code=202)
    async def start(options: NewDebate):
        return await launch(options)

    @app.get("/api/debates/{debate_id}")
    async def get_debate(debate_id: str):
        data = await read_owned(snapshot, debate_id)
        return dict(**data, active=active(debate_id))

    turn_path = "/api/debates/{debate_id}/rounds/{round_id}/agents/{agent_id}"

    @app.get(turn_path)
    async def contribution(debate_id: str, agent_id: str, round_id: int = PathParam(ge=1, le=2**63 - 1)):
        return await read_owned(inspect_turn, debate_id, round_id, agent_id)

    @app.get(turn_path + "/questions")
    async def questions(debate_id: str, agent_id: str, round_id: int = PathParam(ge=1, le=2**63 - 1)):
        try:
            return await read_owned(inspect_questions, debate_id, round_id, agent_id)
        except (ValueError, PermissionError):
            raise HTTPException(409, "Cannot verify question links") from None

    @app.get(turn_path + "/shared-memory")
    async def shared_memory(debate_id: str, agent_id: str, round_id: int = PathParam(ge=1, le=2**63 - 1)):
        try:
            return await read_owned(inspect_shared_memory, debate_id, round_id, agent_id)
        except (ValueError, PermissionError):
            raise HTTPException(409, "Cannot verify shared memory") from None

    def require_permission(options):
        if not allow_diagnostics or not options.confirm:
            raise HTTPException(403, "Private diagnostics require explicit permission")

    @app.post(turn_path + "/memory")
    async def memory(debate_id: str, agent_id: str, options: DiagnosticRequest,
                     round_id: int = PathParam(ge=1, le=2**63 - 1)):
        require_permission(options)
        try:
            return await read_owned(inspect_memory, debate_id, round_id, agent_id)
        except (ValueError, PermissionError):
            raise HTTPException(409, "Cannot verify committed memory") from None

    @app.post(turn_path + "/retrieval-trace")
    async def retrieval_trace(debate_id: str, agent_id: str, options: DiagnosticRequest,
                              round_id: int = PathParam(ge=1, le=2**63 - 1)):
        require_permission(options)
        try:
            return await read_owned(inspect_retrieval, debate_id, round_id, agent_id)
        except (ValueError, PermissionError):
            raise HTTPException(409, "Cannot verify retrieval trace") from None

    @app.post(turn_path + "/beliefs")
    async def beliefs(debate_id: str, agent_id: str, options: DiagnosticRequest,
                      round_id: int = PathParam(ge=1, le=2**63 - 1)):
        require_permission(options)
        try:
            return await read_owned(belief_history, debate_id, round_id, agent_id)
        except (ValueError, PermissionError):
            raise HTTPException(409, "Cannot verify belief history") from None

    @app.post(turn_path + "/diagnostics")
    async def diagnostics(debate_id: str, agent_id: str, options: DiagnosticRequest,
                          round_id: int = PathParam(ge=1, le=2**63 - 1)):
        require_permission(options)
        try:
            return await read_owned(inspect_turn, debate_id, round_id, agent_id, private=True)
        except (ValueError, PermissionError):
            raise HTTPException(409, "Cannot verify private diagnostics") from None

    @app.post("/api/debates/{debate_id}/resume", status_code=202)
    async def resume(debate_id: str, options: RunOptions):
        return await launch(options, debate_id)

    @app.get("/api/debates/{debate_id}/events")
    async def events(debate_id: str, request: Request):
        await read_owned(lookup, debate_id)
        buffer = buffers.get(debate_id)
        cursor = request.headers.get("last-event-id")
        if not buffer:
            # A restart or eviction leaves only the durable snapshot.
            return Response(frame({"event": "stream.reset", "code": "snapshot_required"}),
                            media_type="text/event-stream")
        if buffer.done and buffer.events:
            last = buffer.events[-1]
            if cursor == f"{last.run_id}:{last.sequence}" and last.event in ("debate.completed", "debate.failed"):
                return Response(status_code=204)
        return StreamingResponse(buffer.read(cursor), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    # Mount only the build artifacts. Keep /api, /docs and unknown paths distinct.
    dist = ROOT / "frontend" / "dist"
    if (dist / "index.html").is_file() and (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        async def workspace():
            return FileResponse(dist / "index.html")

    return app

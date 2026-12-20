"""Chat Completions adapters. Keep project credentials out of request previews."""

import json
import os
from dataclasses import dataclass, field
from urllib.request import Request, urlopen

from symposion.paths import ROOT

ENV_FILE = ROOT / ".env"
ENDPOINTS = {
    "deepseek": "https://api.deepseek.com/beta/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
}


def project_settings():
    values = {}
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() in {"DEEPSEEK_API_KEY", "DEEPSEEK_MODEL"}:
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                    value = value[1:-1]
                values[name.strip()] = value
    return values


def add_model_options(parser):
    parser.add_argument("--provider", choices=ENDPOINTS, default="deepseek")
    parser.add_argument("--model", help="Override the provider's default model")


@dataclass(frozen=True)
class ModelClient:
    provider: str
    model: str
    key: str = field(repr=False)

    @classmethod
    def configure(cls, provider, model=None, *, live=True):
        if provider == "deepseek":
            settings = project_settings()
            key = settings.get("DEEPSEEK_API_KEY", "")
            model = model or settings.get("DEEPSEEK_MODEL") or "deepseek-flash"
            if live and not key:
                raise ValueError("Set DEEPSEEK_API_KEY in the project .env file")
        elif provider == "openai":
            key = os.getenv("OPENAI_API_KEY", "")
            model = model or os.getenv("OPENAI_MODEL", "")
            if live and not (key and model):
                raise ValueError("Set OPENAI_API_KEY and provide --model or OPENAI_MODEL")
        else:
            raise ValueError("Unknown provider")
        return cls(provider, model, key)

    def prepare(self, payload):
        body = dict(payload, model=self.model)
        if self.provider == "deepseek":
            body.pop("parallel_tool_calls", None)
            tools = body.get("tools", [])
            if len(tools) == 1 and body.get("tool_choice") == "required":
                body["tool_choice"] = {
                    "type": "function", "function": {"name": tools[0]["function"]["name"]}
                }
            body["thinking"] = {"type": "disabled"}
        return body

    def complete(self, payload):
        if not self.key:
            raise ValueError("Missing provider key")
        request = Request(
            ENDPOINTS[self.provider],
            data=json.dumps(self.prepare(payload)).encode(),
            headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=60) as response:
            return json.load(response)

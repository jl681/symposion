"""Bridge a synchronous debate worker to independent SSE readers on one event loop."""

import asyncio
import json
import logging
from collections import deque

from symposion.mas.events import RuntimeEvent


def frame(data, cursor=None):
    prefix = f"id: {cursor}\n" if cursor else ""
    return f"{prefix}data: {json.dumps(data)}\n\n"


class EventBuffer:
    """Only the event loop touches the buffer. Readers share no consumption cursor."""

    def __init__(self, capacity=512):
        self.events = deque(maxlen=capacity)
        self.changed = asyncio.Event()
        self.done = False

    def append(self, event: RuntimeEvent):
        self.events.append(event)
        # Wake every reader of the previous generation. No reader clears a
        # shared signal while another client is still sending its batch.
        self.changed.set()
        self.changed = asyncio.Event()

    def close(self):
        self.done = True
        self.changed.set()

    async def run(self, execute):
        loop = asyncio.get_running_loop()

        def observe(event):
            loop.call_soon_threadsafe(self.append, event)

        try:
            await asyncio.to_thread(execute, observe)
        except Exception as exc:
            # Never log provider text, file paths or private turn data.
            logging.getLogger(__name__).warning("Debate worker stopped (%s)", type(exc).__name__)
        finally:
            self.close()

    async def read(self, cursor=None):
        # Each iteration copies a bounded batch before yielding to a slow client.
        while True:
            changed = self.changed
            batch = tuple(self.events)
            done = self.done
            start = 0
            if batch:
                first = batch[0]
                if cursor:
                    run_id, _, sequence = cursor.partition(":")
                    if (run_id != first.run_id or not sequence.isascii() or not sequence.isdigit()
                            or len(sequence) > 16 or int(sequence) > batch[-1].sequence):
                        yield frame({"event": "stream.reset", "code": "unknown_cursor"})
                        return
                    start = int(sequence) + 1 - first.sequence
                elif first.sequence > 1:
                    start = -1
                if start < 0:
                    # Refresh the durable snapshot and keep watching new progress.
                    cursor = f"{first.run_id}:{batch[-1].sequence}"
                    yield frame({"event": "stream.reset", "code": "expired_cursor",
                                 "active": not done}, cursor)
                    start = len(batch)
                for event in batch[start:]:
                    cursor = f"{event.run_id}:{event.sequence}"
                    yield frame(event.to_dict(), cursor)
            if done:
                if not batch or batch[-1].event not in ("debate.completed", "debate.failed"):
                    yield frame({"event": "stream.failed", "code": "worker_failure"})
                return
            try:
                await asyncio.wait_for(changed.wait(), timeout=15)
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"

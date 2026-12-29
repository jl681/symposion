import asyncio
import unittest

from symposion.mas.events import RuntimeEvent
from symposion.web.stream import EventBuffer


class BufferTests(unittest.IsolatedAsyncioTestCase):
    async def test_eviction_and_cursor_replay(self):
        buffer = EventBuffer(capacity=2)
        for i in range(1, 4):
            buffer.append(RuntimeEvent("d", "run", "independent", i, 0,
                                       "debate.completed" if i == 3 else "agent.started"))
        buffer.close()
        for cursor in (None, "run:0", "wrong:1", "run:9", "run:not-an-id"):
            rows = [row async for row in buffer.read(cursor)]
            self.assertEqual(len(rows), 1)
            self.assertIn("stream.reset", rows[0])
        rows = [row async for row in buffer.read("run:1")]
        self.assertEqual([row.splitlines()[0] for row in rows], ["id: run:2", "id: run:3"])

    async def test_slow_reader_cannot_miss_a_wakeup(self):
        buffer = EventBuffer()
        buffer.append(RuntimeEvent("d", "run", "independent", 1, 0, "debate.started"))
        reader = buffer.read()
        await reader.__anext__()
        buffer.append(RuntimeEvent("d", "run", "independent", 2, 0, "round.started"))
        other = buffer.read()
        await other.__anext__()
        self.assertIn("round.started", await asyncio.wait_for(reader.__anext__(), 1))
        await reader.aclose()
        await other.aclose()

    async def test_failure_before_first_event_is_redacted(self):
        def fail(observe):
            raise RuntimeError("SECRET")

        buffer = EventBuffer()
        await buffer.run(fail)
        frames = [row async for row in buffer.read()]
        self.assertIn("stream.failed", frames[0])
        self.assertNotIn("SECRET", str(frames))

"""Measure model calls without persisting credentials, messages or completions."""

from time import monotonic


def usage_totals(records):
    """Unknown usage makes the corresponding total unknown, never zero."""
    def total(key):
        values = [row.get(key) if isinstance(row, dict) else None for row in records]
        if all(type(v) is int and v >= 0 for v in values):
            return sum(values)
        return None

    return dict(llm_calls=len(records), input_tokens=total("prompt_tokens"),
                output_tokens=total("completion_tokens"),
                cache_hits=total("prompt_cache_hit_tokens"),
                cache_misses=total("prompt_cache_miss_tokens"))


class Meter:
    """A per-stage client wrapper. Create a fresh instance for each agent turn."""

    def __init__(self, client, *, agent_id, stage):
        self.client = client
        self.model = client.model
        self.agent_id = agent_id
        self.stage = stage
        self.usage = []
        self.seconds = 0.0
        self.errors = 0

    def prepare(self, request):
        return self.client.prepare(request)

    def complete(self, request):
        start = monotonic()
        try:
            response = self.client.complete(request)
        except Exception:
            self.errors += 1
            self.usage.append(None)
            raise
        finally:
            self.seconds += monotonic() - start
        self.usage.append(response.get("usage"))
        return response

    def report(self):
        return dict(agent_id=self.agent_id, stage=self.stage, model=self.model,
                    request_errors=self.errors, llm_ms=round(self.seconds * 1000, 2),
                    **usage_totals(self.usage))

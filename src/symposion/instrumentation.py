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


class BudgetStop(RuntimeError):
    """A blocked call or a paid response that cannot be used."""

    def __init__(self, reason, *, sent=False, usage=None):
        super().__init__(reason)
        self.sent = sent
        self.usage = usage


class BudgetedClient:
    """Share one acceptance limit across the sequential calls of a trial."""

    def __init__(self, client, limit, opening_tokens):
        self.client = client
        self.model = client.model
        self.provider = client.provider
        self.limit = limit
        self.used = opening_tokens

    def prepare(self, request):
        return self.client.prepare(request)

    def charge(self, metrics):
        counts = metrics["input_tokens"], metrics["output_tokens"]
        if self.used is None or None in counts:
            self.used = None
        else:
            self.used += sum(counts)

    def complete(self, request):
        if self.used is None:
            raise BudgetStop("unknown_usage")
        if self.used >= self.limit:
            raise BudgetStop("exhausted")
        try:
            response = self.client.complete(request)
        except Exception:
            self.used = None
            raise
        usage = response.get("usage")
        self.charge(usage_totals([usage]))
        if self.used is None or self.used > self.limit:
            reason = "unknown_usage" if self.used is None else "over_limit"
            raise BudgetStop(reason, sent=True, usage=usage)
        return response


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
        self.stop = None

    def prepare(self, request):
        return self.client.prepare(request)

    def complete(self, request):
        start = monotonic()
        try:
            response = self.client.complete(request)
        except BudgetStop as exc:
            self.stop = str(exc)
            if exc.sent:
                self.usage.append(exc.usage)
            raise
        except Exception:
            self.errors += 1
            self.usage.append(None)
            raise
        finally:
            self.seconds += monotonic() - start
        self.usage.append(response.get("usage"))
        return response

    def report(self):
        result = dict(agent_id=self.agent_id, stage=self.stage, model=self.model,
                      request_errors=self.errors, llm_ms=round(self.seconds * 1000, 2),
                      **usage_totals(self.usage))
        if isinstance(self.client, BudgetedClient):
            result.update(calls=[usage_totals([u]) for u in self.usage], budget_stop=self.stop)
        return result

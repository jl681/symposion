"""Validate and aggregate usage for topology and debate memory evaluations."""

from math import isfinite

from .reports import usage


def estimate(totals, rates):
    """Rates per million cache-hit input, cache-miss input and output tokens."""
    if rates is None:
        return None
    counts = [totals[k] for k in ("cache_hits", "cache_misses", "output_tokens")]
    if None in counts or sum(counts[:2]) != totals["input_tokens"]:
        return None
    return sum(n * rate for n, rate in zip(counts, rates, strict=True)) / 1_000_000


def ratio(numerator, denominator):
    return numerator / denominator if denominator and numerator is not None else None


def _total(records, key):
    values = [m.get(key) for m in records]
    return None if None in values else sum(values)


def totals(records, rates=None):
    """Preserve unknown counts, including when aggregating whole trials."""
    result = usage(records)
    result["cache_hits"] = _total(records, "cache_hits")
    result["cache_misses"] = _total(records, "cache_misses")
    inputs, outputs = result["input_tokens"], result["output_tokens"]
    result["tokens"] = inputs + outputs if None not in (inputs, outputs) else None
    result["cache_hit_rate"] = ratio(result["cache_hits"], inputs)
    result["input_per_call"] = ratio(inputs, result["llm_calls"])
    result["estimated_cost"] = estimate(result, rates)
    return result


def check_metrics(metrics):
    for key in ("llm_calls", "request_errors", "input_tokens", "output_tokens", "cache_hits", "cache_misses"):
        value = metrics.get(key)
        if value is None and key not in ("llm_calls", "request_errors"):
            continue
        if type(value) is not int or value < 0:
            raise ValueError(f"Invalid usage measurement: {key}")
    elapsed = metrics["llm_ms"]
    if (type(elapsed) not in (float, int) or not isfinite(elapsed) or elapsed < 0
            or metrics["request_errors"] > metrics["llm_calls"]):
        raise ValueError("Invalid elapsed time or request error count")
    hits, misses, inputs = (metrics.get(k) for k in ("cache_hits", "cache_misses", "input_tokens"))
    if None not in (hits, misses, inputs) and hits + misses != inputs:
        raise ValueError("Cache split does not match input tokens")


def validate_rates(rates):
    if rates is not None and (len(rates) != 3 or not all(isfinite(v) and v >= 0 for v in rates)):
        raise ValueError("Expected three finite nonnegative rates per million tokens")

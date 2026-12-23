"""Pipeline tracing: a @trace decorator for each Aegis step.

Every decorated step is recorded twice:
- locally, as a line in artifacts/traces.jsonl (always on; feeds the dashboard), and
- as an OpenTelemetry span (aegis/observability/otel.py), so LLM calls made inside the step
  nest under it. Spans are only exported when OTEL_EXPORTER_OTLP_ENDPOINT is set.
"""
from __future__ import annotations

import functools
import json
import time
from datetime import datetime, timezone

from aegis.config import ARTIFACTS_DIR
from aegis.observability import otel

otel.setup()

_TRACE_FILE = ARTIFACTS_DIR / "traces.jsonl"


def _emit(span: dict) -> None:
    with _TRACE_FILE.open("a") as f:
        f.write(json.dumps(span) + "\n")


def trace(name: str):
    """Decorator recording name, latency, ok/error for each span."""

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            span = {
                "name": name,
                "ts": datetime.now(timezone.utc).isoformat(),
                "ok": True,
            }
            try:
                with otel.tracer.start_as_current_span(name):
                    return fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - record then re-raise
                span["ok"] = False
                span["error"] = repr(exc)
                raise
            finally:
                span["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
                _emit(span)

        return wrapper

    return decorator

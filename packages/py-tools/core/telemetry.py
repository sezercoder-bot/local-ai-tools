"""Thread-safe in-memory per-tool telemetry metrics (call count, avg/p95 latency, error rate)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
import threading
import time
from typing import Any


def _percentile(samples: list[float], pct: float) -> float:
    """Compute nearest-rank percentile for a list of non-negative latency samples."""

    if not samples:
        return 0.0
    ordered = sorted(samples)
    idx = math.ceil((pct / 100.0) * len(ordered)) - 1
    idx = max(0, min(len(ordered) - 1, idx))
    return round(ordered[idx], 3)


@dataclass
class _ToolMetricRecord:
    calls: int = 0
    ok_count: int = 0
    error_count: int = 0
    total_latency_ms: float = 0.0
    min_latency_ms: float | None = None
    max_latency_ms: float | None = None
    last_status: str = ""
    last_called_at: str = ""
    samples: deque[float] = field(default_factory=lambda: deque(maxlen=1000))


class ToolTelemetry:
    """Tracks in-memory execution metrics per tool for MCP v2 and local runners."""

    def __init__(self, max_samples_per_tool: int = 1000) -> None:
        if max_samples_per_tool < 1:
            raise ValueError("max_samples_per_tool must be at least 1")
        self._max_samples = max_samples_per_tool
        self._lock = threading.Lock()
        self._started_monotonic = time.monotonic()
        self._started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._records: dict[str, _ToolMetricRecord] = {}
        self._all_samples: deque[float] = deque(maxlen=max_samples_per_tool * 4)

    def record(self, tool_name: str, *, ok: bool, latency_ms: float) -> None:
        """Record one completed tool invocation."""

        key = tool_name.strip() if isinstance(tool_name, str) and tool_name.strip() else "<invalid>"
        elapsed = max(0.0, float(latency_ms)) if math.isfinite(latency_ms) else 0.0
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        with self._lock:
            rec = self._records.get(key)
            if rec is None:
                rec = _ToolMetricRecord(samples=deque(maxlen=self._max_samples))
                self._records[key] = rec
            rec.calls += 1
            if ok:
                rec.ok_count += 1
                rec.last_status = "ok"
            else:
                rec.error_count += 1
                rec.last_status = "error"
            rec.total_latency_ms += elapsed
            rec.min_latency_ms = elapsed if rec.min_latency_ms is None else min(rec.min_latency_ms, elapsed)
            rec.max_latency_ms = elapsed if rec.max_latency_ms is None else max(rec.max_latency_ms, elapsed)
            rec.last_called_at = now
            rec.samples.append(elapsed)
            self._all_samples.append(elapsed)

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of aggregate and per-tool telemetry."""

        with self._lock:
            total_calls = 0
            total_ok = 0
            total_errors = 0
            total_latency = 0.0
            tools_out: dict[str, dict[str, Any]] = {}

            for name in sorted(self._records.keys()):
                rec = self._records[name]
                total_calls += rec.calls
                total_ok += rec.ok_count
                total_errors += rec.error_count
                total_latency += rec.total_latency_ms
                tools_out[name] = {
                    "calls": rec.calls,
                    "ok_count": rec.ok_count,
                    "error_count": rec.error_count,
                    "error_rate": round(rec.error_count / rec.calls, 4) if rec.calls else 0.0,
                    "avg_latency_ms": round(rec.total_latency_ms / rec.calls, 3) if rec.calls else 0.0,
                    "p95_latency_ms": _percentile(list(rec.samples), 95.0),
                    "min_latency_ms": round(rec.min_latency_ms, 3) if rec.min_latency_ms is not None else 0.0,
                    "max_latency_ms": round(rec.max_latency_ms, 3) if rec.max_latency_ms is not None else 0.0,
                    "last_status": rec.last_status,
                    "last_called_at": rec.last_called_at,
                }

            overall_p95 = _percentile(list(self._all_samples), 95.0)
            uptime = round(max(0.0, time.monotonic() - self._started_monotonic), 3)

            return {
                "started_at": self._started_at,
                "uptime_seconds": uptime,
                "summary": {
                    "total_calls": total_calls,
                    "ok_count": total_ok,
                    "error_count": total_errors,
                    "error_rate": round(total_errors / total_calls, 4) if total_calls else 0.0,
                    "avg_latency_ms": round(total_latency / total_calls, 3) if total_calls else 0.0,
                    "p95_latency_ms": overall_p95,
                    "tools_invoked": len(tools_out),
                },
                "tools": tools_out,
            }

    def reset(self) -> None:
        """Clear all recorded metrics."""

        with self._lock:
            self._records.clear()
            self._all_samples.clear()
            self._started_monotonic = time.monotonic()
            self._started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

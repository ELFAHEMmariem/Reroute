"""Append-only JSONL audit trail of every MCP tool call (what/when/how long)."""
from __future__ import annotations

import functools
import json
import os
import time
from datetime import datetime, timezone

AUDIT_LOG = os.getenv("AUDIT_LOG", "audit.jsonl")


def _write(entry: dict) -> None:
    try:
        with open(AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass  # auditing must never break the tool


def audited(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        start, status = time.perf_counter(), "ok"
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            status = f"error:{type(exc).__name__}"
            raise
        finally:
            _write({
                "ts": datetime.now(timezone.utc).isoformat(),
                "tool": fn.__name__,
                "args": kwargs or list(args),
                "status": status,
                "ms": round((time.perf_counter() - start) * 1000, 1),
            })
    return wrapper

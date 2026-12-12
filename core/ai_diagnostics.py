"""Secret-free structured diagnostics for explicit AI operations."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock


_LOCK=Lock()
_PATH=Path(__file__).resolve().parents[1]/"data"/"ai_diagnostics.jsonl"
_EVENT_SINK=None


def set_event_sink(sink):
    """Set the optional UI-thread bridge for account-scoped diagnostic sync."""
    global _EVENT_SINK
    with _LOCK:_EVENT_SINK=sink


def record_ai_operation(*,operation,model,started_at,duration_ms,status,error_type=None,api_status=None,
                        retries=0,generated=0,rejected=0):
    row={"timestamp":datetime.now(timezone.utc).isoformat(timespec="seconds"),"operation":str(operation),
        "model":str(model),"started_at":str(started_at),"duration_ms":max(0,int(duration_ms)),"status":str(status),
        "api_status":api_status,"error_type":error_type,"retries":max(0,int(retries)),
        "generated":max(0,int(generated)),"rejected":max(0,int(rejected))}
    encoded=json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n"
    try:
        with _LOCK:
            _PATH.parent.mkdir(parents=True,exist_ok=True)
            if _PATH.exists() and _PATH.stat().st_size>1_000_000:
                _PATH.replace(_PATH.with_suffix(".jsonl.1"))
            with _PATH.open("a",encoding="utf-8") as stream:stream.write(encoded)
    except OSError:
        # Diagnostics must never turn a successful user operation into a failure.
        pass
    try:
        with _LOCK:sink=_EVENT_SINK
        if sink:sink({key:row[key] for key in ("timestamp","operation","model","duration_ms","status","api_status","error_type","retries","generated","rejected")})
    except Exception:
        # Telemetry is optional and must never interfere with the AI operation.
        pass


def error_category(exc):
    text=str(exc).casefold(); name=type(exc).__name__.casefold()
    if "not configured" in text or "не настроен" in text:return "missing_key"
    if any(key in text for key in ("401","unauthorized","invalid api key")):return "invalid_key"
    if any(key in text for key in ("403","permission_denied","permission")):return "permissions"
    if "400" in text and any(key in text for key in ("invalid_argument","unexpected model name format","model name","model id")):return "invalid_model_format"
    if any(key in text for key in ("404","not_found","model not found","not supported")):return "model_unavailable"
    if any(key in text for key in ("429","resource_exhausted","quota")):return "rate_limit_or_quota"
    if any(key in text for key in ("504","deadline_exceeded","deadline expired","timeout","timed out")):return "timeout"
    if isinstance(exc,json.JSONDecodeError):return "invalid_json"
    if "validation" in name or "математ" in text or "ответ не совпадает" in text:return "math_validation"
    if isinstance(exc,OSError):return "local_save"
    return "api_or_operation_error"

"""Provider-neutral extraction and parsing for structured model responses."""

import json


class EmptyModelResponse(RuntimeError):
    pass


class TruncatedModelResponse(RuntimeError):
    pass


class InvalidModelJSON(RuntimeError):
    pass


def response_value(response, key):
    if isinstance(response, dict):
        return response.get(key)
    try:
        return getattr(response, key, None)
    except Exception:
        return None


def finish_reason(response):
    choices = response_value(response, "choices")
    if isinstance(choices, list) and choices:
        value = response_value(choices[0], "finish_reason")
        if value is not None:
            return str(value).casefold()
    candidates = response_value(response, "candidates")
    if isinstance(candidates, list) and candidates:
        value = response_value(candidates[0], "finish_reason")
        if value is not None:
            return str(value).casefold()
    return ""


def _json_text(value):
    try:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return ""


def extract_response_text(value):
    """Extract only assistant text or explicitly parsed/tool JSON, across SDK shapes."""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)) or value is None:
        return ""
    if isinstance(value, list):
        return "".join(extract_response_text(item) for item in value)
    if not isinstance(value, dict):
        dump = getattr(value, "model_dump", None)
        if callable(dump):
            try:
                value = dump(exclude_none=True)
            except Exception:
                value = None
        if not isinstance(value, dict):
            # Some SDKs expose text only through a property not present in model_dump.
            for key in ("output_text", "text", "content", "candidates", "choices"):
                candidate = response_value(value, key)
                if candidate is not None:
                    text = extract_response_text(candidate)
                    if text.strip():
                        return text
            return ""
    for key in ("parsed", "json", "arguments"):
        if key in value and isinstance(value[key], (dict, list)):
            return _json_text(value[key])
        if key in value and isinstance(value[key], str) and value[key].strip():
            return value[key]
    for key in ("output_text", "text", "content", "parts", "choices", "message", "candidates", "output", "tool_calls", "function_call", "function"):
        if key not in value:
            continue
        text = extract_response_text(value[key])
        if text.strip():
            return text
    return ""


def parse_json_response(text):
    """Parse raw JSON or a single fenced JSON block without inventing missing data."""
    raw = str(text or "").strip()
    if not raw:
        raise EmptyModelResponse("Модель завершила генерацию без текста ответа.")
    if raw.startswith("```"):
        lines = raw.splitlines()
        if len(lines) >= 3 and lines[-1].strip() == "```":
            raw = "\n".join(lines[1:-1]).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidModelJSON("Ответ модели получен, но его JSON повреждён или содержит лишний текст.") from exc


def ensure_not_truncated(response):
    reason = finish_reason(response)
    if "content_filter" in reason or "safety" in reason:
        raise RuntimeError("Провайдер остановил ответ фильтром безопасности. Измените формулировку задания.")
    if "length" in reason or "max_tokens" in reason:
        raise TruncatedModelResponse("Ответ модели обрезан из-за ограничения длины. Повторите генерацию меньшей порцией.")

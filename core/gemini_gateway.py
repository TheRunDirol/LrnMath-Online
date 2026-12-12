"""One shared Gemini client for chat and explicitly requested study generation."""

import os
import random
import re
import ssl
import threading
import time
from datetime import datetime, timezone
from core.ai_cancellation import AIRequestCancelled
from core.ai_response import EmptyModelResponse, extract_response_text, ensure_not_truncated, parse_json_response

from core.ai_diagnostics import error_category, record_ai_operation


DEFAULT_MODEL = "gemini-3.8-flash"


def _normalize_model_name(value):
    """Return the bare Gemini API model ID expected by google-genai."""
    model=str(value or "").strip()
    for _ in range(2):
        while len(model)>=2 and model[0]==model[-1] and model[0] in ("'",'"'):
            model=model[1:-1].strip()
        if model.upper().startswith("GEMINI_MODEL="):
            model=model.split("=",1)[1].strip()
        else:
            break
    while model.startswith("models/"):
        model=model[len("models/"):].strip()
    return model


class GeminiGateway:
    def __init__(self, client, api_key, model=DEFAULT_MODEL):
        self.client = client
        self._api_key = api_key
        self.model = _normalize_model_name(model) or DEFAULT_MODEL
        self._cancel_event = None
        self._close_lock = threading.Lock()
        self._closed = False

    def set_cancel_event(self, event):
        self._cancel_event = event

    def cancel(self):
        if self._cancel_event:
            self._cancel_event.set()
        self.close()

    def close(self):
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        close = getattr(self.client, "close", None)
        if close:
            close()

    @classmethod
    def from_environment(cls):
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key:
            raise RuntimeError("ИИ не настроен. Укажите локальный ключ доступа в настройках запуска.")
        model = _normalize_model_name(os.getenv("GEMINI_MODEL", DEFAULT_MODEL)) or DEFAULT_MODEL
        try:
            from google import genai
            try: timeout_ms = max(10000, min(120000, int(os.getenv("AI_TIMEOUT_MS", os.getenv("GEMINI_TIMEOUT_MS", "45000")))))
            except (TypeError, ValueError): timeout_ms = 45000
            client = genai.Client(api_key=key, http_options=genai.types.HttpOptions(timeout=timeout_ms))
        except Exception as exc:
            raise RuntimeError(_safe_error(exc, key)) from exc
        return cls(client, key, model)

    def chat(self, prompt, history, system_instruction):
        started=time.monotonic(); started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"); tracker={"retries":0}
        # Preserve useful context if the user changed providers during this chat.
        if history and any(isinstance(item,dict) and item.get("role") in {"user","assistant"} for item in history):
            transcript="\n".join(f"{item['role']}: {item['content']}" for item in history
                if isinstance(item,dict) and item.get("role") in {"user","assistant"} and isinstance(item.get("content"),str))
            if transcript:prompt=f"Предыдущий диалог:\n{transcript}\n\nТекущий вопрос:\n{prompt}"
            history=[]
        request_history = [*history, {"type": "user_input", "content": [{"type": "text", "text": prompt}]}]
        try:
            interaction = self._retry(lambda:self.client.interactions.create(model=self.model, input=request_history,
                store=False, system_instruction=system_instruction),tracker=tracker,cancel_event=self._cancel_event)
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.")
            answer = (interaction.output_text or "").strip()
            if not answer: raise RuntimeError("ИИ вернул пустой ответ.")
            steps = [step.model_dump(exclude_none=True) for step in interaction.steps]
            self._log("chat",started,started_at,tracker,"success",generated=1)
            return answer, [*request_history, *steps]
        except Exception as exc:
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.") from exc
            self._log("chat",started,started_at,tracker,"failed",error_category(exc),_status_code(exc))
            raise RuntimeError(_safe_error(exc, self._api_key)) from exc

    def generate_json(self, prompt, schema, *, system_instruction, max_output_tokens=6000, on_stage=None, operation="structured_generation"):
        started=time.monotonic(); started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"); tracker={"retries":0}
        try:
            if on_stage:on_stage("GENERATING")
            response = self._retry(lambda:self.client.models.generate_content(model=self.model, contents=prompt,
                config={"system_instruction": system_instruction, "response_mime_type": "application/json",
                        "response_schema": schema, "max_output_tokens": max_output_tokens,
                        "temperature": 0.35}),tracker=tracker,cancel_event=self._cancel_event)
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.")
            ensure_not_truncated(response)
            text=extract_response_text(response).strip()
            if not text: raise EmptyModelResponse("Модель завершила генерацию без текста ответа.")
            if on_stage:on_stage("PARSING")
            payload=parse_json_response(text)
            if not isinstance(payload,dict):raise ValueError("Ответ должен быть JSON-объектом, но получена другая структура.")
            generated=len(payload.get("questions",[])) if isinstance(payload,dict) else 0
            self._log(operation,started,started_at,tracker,"success",generated=generated)
            return payload
        except Exception as exc:
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.") from exc
            self._log(operation,started,started_at,tracker,"failed",error_category(exc),_status_code(exc))
            raise RuntimeError(_safe_error(exc, self._api_key)) from exc

    def check_connection(self):
        """Issue exactly one minimal request; callers must invoke this explicitly."""
        started=time.monotonic(); started_at=datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            response=self.client.models.generate_content(model=self.model,contents="Reply with OK.",
                config={"max_output_tokens":8,"temperature":0})
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Проверка ИИ отменена.")
            if not extract_response_text(response).strip():raise EmptyModelResponse("Модель завершила проверочный запрос без текста ответа.")
            self._log("connection_check",started,started_at,{"retries":0},"success",generated=1)
            return True
        except Exception as exc:
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос проверки ИИ отменён.") from exc
            self._log("connection_check",started,started_at,{"retries":0},"failed",error_category(exc),_status_code(exc))
            raise RuntimeError(_safe_error(exc,self._api_key)) from exc

    def _log(self,operation,started,started_at,tracker,status,error_type=None,api_status=None,generated=0,rejected=0):
        record_ai_operation(operation=operation,model=self.model,started_at=started_at,
            duration_ms=(time.monotonic()-started)*1000,status=status,error_type=error_type,
            api_status=api_status,retries=tracker.get("retries",0),generated=generated,rejected=rejected)

    @staticmethod
    def _retry(request, attempts=3, tracker=None, cancel_event=None):
        for attempt in range(attempts):
            if cancel_event and cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.")
            try:
                return request()
            except Exception as exc:
                if cancel_event and cancel_event.is_set():
                    raise AIRequestCancelled("Запрос ИИ отменён.") from exc
                if attempt + 1 == attempts or not _is_transient(exc):
                    raise
                if tracker is not None:tracker["retries"]=tracker.get("retries",0)+1
                delay=0.8 * (2 ** attempt) * random.uniform(0.85, 1.15)
                if cancel_event and cancel_event.wait(delay):
                    raise AIRequestCancelled("Запрос ИИ отменён.") from exc
                if not cancel_event:time.sleep(delay)


def _safe_error(exc, api_key):
    if isinstance(exc, EmptyModelResponse) or type(exc).__name__ in {"TruncatedModelResponse", "InvalidModelJSON"}:
        return str(exc)
    text = str(exc).replace(api_key, "[ключ скрыт]") if api_key else str(exc)
    text = re.sub(r"gemini", "ИИ", text, flags=re.IGNORECASE)
    lowered=text.casefold()
    if "proxy" in lowered and any(token in lowered for token in ("tunnel", "connect", "ssl", "error")):
        return "Ошибка сетевого proxy при подключении к сервису ИИ. Проверьте системную proxy-конфигурацию и доступ к Google API."
    if isinstance(exc, ssl.SSLError) or "wrong_version_number" in lowered or "ssl:" in lowered:
        return "Ошибка TLS при подключении к сервису ИИ. Проверьте HTTPS, доступ к Google API и сетевой proxy."
    if any(token in lowered for token in ("service_unavailable", "503", "high demand", "temporarily unavailable")):
        return "ИИ временно перегружен (503). Сервис не принял запрос после нескольких попыток. Повторите отправку через несколько минут."
    if any(token in lowered for token in ("resource_exhausted", "quota", "429")):
        return "Достигнут лимит запросов ИИ (429). Проверьте доступ или повторите позже."
    if any(token in lowered for token in ("unauthorized", "permission_denied", " 401", " 403")):
        return "ИИ отклонил доступ (401/403). Проверьте локальную настройку ключа и доступа к модели."
    if "400" in lowered and any(token in lowered for token in (
        "invalid_argument", "unexpected model name format", "model name", "model id",
    )):
        return "Gemini API отклонил формат имени модели (400). Укажите API ID, например gemini-3.8-flash, без кавычек и префикса models/."
    if any(token in lowered for token in ("404", "not_found", "model not found", "not supported")):
        return "Выбранная модель недоступна для этого ключа или проекта. Выберите доступную модель в настройках ИИ."
    if any(token in lowered for token in ("504", "deadline_exceeded", "deadline expired")):
        return "Запрос превысил время обработки сервиса (504). Уменьшите размер задания или повторите позже."
    return f"{type(exc).__name__}: {text[:500]}"


def _status_code(exc):
    for item in (getattr(exc,"code",None),getattr(exc,"status_code",None),getattr(getattr(exc,"response",None),"status_code",None)):
        if isinstance(item,int):return item
    match=re.search(r"\b(400|401|403|404|408|429|500|503|504)\b",str(exc))
    return int(match.group(1)) if match else None


def _is_transient(exc):
    text=str(exc).casefold()
    return any(token in text for token in (
        "service_unavailable", "503", "high demand", "temporarily unavailable", "429", "resource_exhausted",
        "internalservererror", "500", "504", "deadline_exceeded", "deadline expired", "connection reset", "timed out", "timeout",
    ))

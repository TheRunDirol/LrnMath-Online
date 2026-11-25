"""Provider selection and OpenAI-compatible gateway for chat and JSON generation."""

import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core.ai_diagnostics import error_category, record_ai_operation
from core.gemini_gateway import DEFAULT_MODEL, GeminiGateway


PROVIDERS = {
    "gemini": {
        "label": "Google Gemini", "key_env": "GEMINI_API_KEY", "model_env": "GEMINI_MODEL",
        "base_env": None, "default_model": DEFAULT_MODEL, "default_url": "",
        "models": [DEFAULT_MODEL, "gemini-3.6-flash", "gemini-2.5-flash-lite"],
    },
    "openai": {
        "label": "OpenAI / ChatGPT API", "key_env": "OPENAI_API_KEY", "model_env": "OPENAI_MODEL",
        "base_env": "OPENAI_BASE_URL", "default_model": "gpt-4.1-mini", "default_url": "https://api.openai.com/v1",
        "models": ["gpt-4.1-mini", "gpt-4o-mini", "gpt-4.1"],
    },
    "deepseek": {
        "label": "DeepSeek API", "key_env": "DEEPSEEK_API_KEY", "model_env": "DEEPSEEK_MODEL",
        "base_env": "DEEPSEEK_BASE_URL", "default_model": "deepseek-flash", "default_url": "https://api.deepseek.com",
        "models": ["deepseek-flash", "deepseek-v4-pro"],
    },
    "custom": {
        "label": "Другой OpenAI-compatible API", "key_env": "CUSTOM_AI_API_KEY", "model_env": "CUSTOM_AI_MODEL",
        "base_env": "CUSTOM_AI_BASE_URL", "default_model": "", "default_url": "",
        "models": [],
    },
}


def get_active_provider():
    provider = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    return provider if provider in PROVIDERS else "custom"


def get_provider_model(provider=None):
    config = PROVIDERS[provider or get_active_provider()]
    return os.getenv(config["model_env"], "").strip() or config["default_model"]


def get_provider_api_key(provider=None):
    return os.getenv(PROVIDERS[provider or get_active_provider()]["key_env"], "").strip()


def is_ai_configured(provider=None):
    return bool(get_provider_api_key(provider))


def create_ai_gateway():
    provider = get_active_provider()
    if provider == "gemini":
        return GeminiGateway.from_environment()
    config = PROVIDERS[provider]
    api_key = get_provider_api_key(provider)
    model = get_provider_model(provider)
    base_url = os.getenv(config["base_env"], config["default_url"]).strip() if config["base_env"] else ""
    if not api_key:
        raise RuntimeError(f"Для {config['label']} не задан API-ключ. Откройте настройки ИИ.")
    if not model:
        raise RuntimeError("Укажите API ID модели в настройках ИИ.")
    if not base_url:
        raise RuntimeError("Укажите API URL OpenAI-compatible сервиса в настройках ИИ.")
    timeout_ms = _timeout_ms()
    return OpenAICompatibleGateway(api_key, model, base_url, timeout_ms, provider)


def _timeout_ms():
    try:
        return max(10000, min(120000, int(os.getenv("AI_TIMEOUT_MS", os.getenv("GEMINI_TIMEOUT_MS", "45000")))))
    except (TypeError, ValueError):
        return 45000


class OpenAICompatibleGateway:
    """HTTP chat/completions client for OpenAI, DeepSeek, and compatible APIs."""

    def __init__(self, api_key, model, base_url, timeout_ms=45000, provider="custom"):
        self._api_key = api_key
        self.model = model.strip()
        self.base_url = base_url.strip().rstrip("/")
        self.timeout = max(10, min(120, int(timeout_ms / 1000)))
        self.provider = provider
        if self.base_url.endswith("/chat/completions"):
            self.endpoint = self.base_url
        else:
            self.endpoint = self.base_url + "/chat/completions"

    def _request(self, messages, *, max_tokens=1000, json_mode=False):
        body = {"model": self.model, "messages": messages}
        if self.provider == "openai":
            body["max_completion_tokens"] = int(max_tokens)
        else:
            body["max_tokens"] = int(max_tokens)
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        request = Request(self.endpoint, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                          headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                          method="POST")
        last_error = None
        for attempt in range(3):
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                content = payload["choices"][0]["message"].get("content")
                if isinstance(content, list):
                    content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
                if not isinstance(content, str) or not content.strip():
                    raise RuntimeError("API вернул пустой ответ. Проверьте выбранную модель и её доступ.")
                return content.strip()
            except HTTPError as exc:
                response_text = exc.read().decode("utf-8", errors="replace")[:2000]
                last_error = RuntimeError(f"HTTP {exc.code}: {response_text}")
                if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                    raise last_error from exc
            except (URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt == 2:
                    raise
            if last_error and attempt < 2:
                time.sleep(.7 * (2 ** attempt))
        raise RuntimeError(str(last_error or "Неизвестная ошибка API"))

    def chat(self, prompt, history, system_instruction):
        started = time.monotonic(); started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            messages = [{"role": "system", "content": system_instruction}]
            messages.extend(_history_as_messages(history))
            messages.append({"role": "user", "content": prompt})
            answer = self._request(messages, max_tokens=2000)
            self._log("chat", started, started_at, "success")
            conversation = _history_as_messages(history)
            conversation.extend([{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}])
            return answer, conversation[-24:]
        except Exception as exc:
            self._log("chat", started, started_at, "failed", exc)
            raise RuntimeError(_safe_compatible_error(exc, self._api_key)) from exc

    def generate_json(self, prompt, schema, *, system_instruction, max_output_tokens=6000,
                      on_stage=None, operation="structured_generation"):
        started = time.monotonic(); started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            if on_stage: on_stage("GENERATING")
            schema_text = json.dumps(_standard_schema(schema), ensure_ascii=False, separators=(",", ":"))
            system = (system_instruction + "\n\nВерни один корректный JSON-объект, без Markdown и комментариев. "
                      "Структура JSON должна соответствовать этой схеме: " + schema_text)
            try:
                text = self._request([{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                                     max_tokens=max_output_tokens, json_mode=True)
            except RuntimeError as exc:
                # Some OpenAI-compatible hosts do not implement response_format.
                if not any(token in str(exc).casefold() for token in ("response_format", "json_object", "unsupported parameter")):
                    raise
                text = self._request([{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                                     max_tokens=max_output_tokens, json_mode=False)
            if on_stage: on_stage("PARSING")
            payload = json.loads(text)
            if not isinstance(payload, dict):
                raise ValueError("Модель должна вернуть JSON-объект.")
            generated = len(payload.get("questions", [])) if isinstance(payload.get("questions"), list) else 0
            self._log(operation, started, started_at, "success", generated=generated)
            return payload
        except Exception as exc:
            self._log(operation, started, started_at, "failed", exc)
            raise RuntimeError(_safe_compatible_error(exc, self._api_key)) from exc

    def check_connection(self):
        started = time.monotonic(); started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            self._request([{"role": "user", "content": "Reply with OK."}], max_tokens=16)
            self._log("connection_check", started, started_at, "success", generated=1)
            return True
        except Exception as exc:
            self._log("connection_check", started, started_at, "failed", exc)
            raise RuntimeError(_safe_compatible_error(exc, self._api_key)) from exc

    def _log(self, operation, started, started_at, status, exc=None, generated=0):
        record_ai_operation(operation=operation, model=f"{self.provider}:{self.model}", started_at=started_at,
                             duration_ms=(time.monotonic() - started) * 1000, status=status,
                             error_type=error_category(exc) if exc else None,
                             api_status=_http_status(exc) if exc else None,
                             generated=generated)


def _history_as_messages(history):
    """Normalize both OpenAI message history and legacy Gemini interaction steps."""
    result = []
    for item in history or []:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        if role in {"user", "assistant"} and isinstance(item.get("content"), str):
            result.append({"role": role, "content": item["content"]})
        elif item.get("type") == "user_input":
            text = _extract_text(item.get("content"))
            if text: result.append({"role": "user", "content": text})
        else:
            text = _extract_text(item)
            if text and item.get("type") in {"text", "message", "model_output", "assistant_message"}:
                result.append({"role": "assistant", "content": text})
    return result[-24:]


def _extract_text(value):
    if isinstance(value, str): return value
    if isinstance(value, list): return "".join(_extract_text(item) for item in value)
    if isinstance(value, dict):
        if isinstance(value.get("text"), str): return value["text"]
        for key in ("content", "output_text", "parts"):
            if key in value:
                found = _extract_text(value[key])
                if found: return found
    return ""


def _standard_schema(value):
    if isinstance(value, list): return [_standard_schema(item) for item in value]
    if not isinstance(value, dict): return value
    result = {}
    for key, item in value.items():
        if key == "type" and isinstance(item, str): result[key] = item.lower()
        else: result[key] = _standard_schema(item)
    return result


def _http_status(exc):
    for value in (getattr(exc, "code", None), getattr(exc, "status", None), getattr(exc, "status_code", None)):
        if isinstance(value, int): return value
    match = re.search(r"\b(400|401|402|403|404|408|429|500|502|503|504)\b", str(exc))
    return int(match.group(1)) if match else None


def _safe_compatible_error(exc, api_key):
    text = str(exc).replace(api_key, "[ключ скрыт]") if api_key else str(exc)
    lowered = text.casefold()
    status = _http_status(exc)
    if status in (401, 403): return "API отклонил ключ или запретил доступ. Проверьте провайдера и API-ключ в настройках ИИ."
    if status == 402: return "Провайдер сообщил о проблеме с оплатой или балансом аккаунта API."
    if status == 404: return "API не нашёл адрес или модель. Проверьте API URL и точный ID модели."
    if status == 429: return "Провайдер ограничил частоту запросов или исчерпан лимит. Повторите позже или проверьте квоту."
    if status in (500, 502, 503, 504): return f"Сервис ИИ временно недоступен ({status}). Попробуйте повторить запрос позже."
    if "timed out" in lowered or "timeout" in lowered: return "Время ожидания API истекло. Проверьте соединение или увеличьте тайм-аут."
    if isinstance(exc, json.JSONDecodeError): return "Модель вернула ответ, который не удалось разобрать как JSON. Повторите запрос или выберите другую модель."
    return f"{type(exc).__name__}: {text[:500]}"

"""Provider selection and OpenAI-compatible gateway for chat and JSON generation."""

import json
import http.client
import errno
import os
import re
import select
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from core.ai_cancellation import AIRequestCancelled
from core.ai_response import EmptyModelResponse, extract_response_text, ensure_not_truncated, parse_json_response
from core.ai_diagnostics import error_category, record_ai_operation
from core.gemini_gateway import DEFAULT_MODEL, GeminiGateway


class _RetryableHTTPResponse(RuntimeError):
    pass


class _CancelableHTTPConnection(http.client.HTTPConnection):
    """HTTP connection whose DNS-resolved TCP connect can be cancelled cooperatively."""
    def __init__(self, host, port=None, *, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, cancel_event=None):
        super().__init__(host, port, timeout=timeout)
        self.cancel_event=cancel_event

    def connect(self):
        if self.cancel_event and self.cancel_event.is_set():
            raise AIRequestCancelled("Запрос ИИ отменён.")
        addresses=socket.getaddrinfo(self.host,self.port,type=socket.SOCK_STREAM)
        last_error=None
        in_progress={errno.EINPROGRESS,errno.EWOULDBLOCK,errno.EALREADY,errno.EINTR,10035,10036,10037}
        deadline=time.monotonic()+(self.timeout if isinstance(self.timeout,(int,float)) else 30)
        for family,socktype,proto,_,address in addresses:
            sock=socket.socket(family,socktype,proto)
            self.sock=sock
            try:
                sock.setblocking(False)
                result=sock.connect_ex(address)
                while result in in_progress:
                    if self.cancel_event and self.cancel_event.is_set():
                        raise AIRequestCancelled("Запрос ИИ отменён.")
                    remaining=deadline-time.monotonic()
                    if remaining<=0:
                        raise TimeoutError("Connection timed out")
                    _,writable,exceptional=select.select([], [sock], [sock], min(.1,remaining))
                    if exceptional:
                        result=sock.getsockopt(socket.SOL_SOCKET,socket.SO_ERROR)
                    elif writable:
                        result=sock.getsockopt(socket.SOL_SOCKET,socket.SO_ERROR)
                if result:
                    raise OSError(result, "Connection failed")
                sock.settimeout(self.timeout)
                if self.cancel_event and self.cancel_event.is_set():
                    raise AIRequestCancelled("Запрос ИИ отменён.")
                return
            except AIRequestCancelled:
                sock.close(); self.sock=None
                raise
            except OSError as exc:
                last_error=exc
                sock.close(); self.sock=None
                if self.cancel_event and self.cancel_event.is_set():
                    raise AIRequestCancelled("Запрос ИИ отменён.") from exc
        if last_error:
            raise last_error
        raise OSError("No usable address for API host")


class _CancelableHTTPSConnection(_CancelableHTTPConnection):
    default_port = 443

    def __init__(self, host, port=None, *, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, cancel_event=None):
        super().__init__(host,port,timeout=timeout,cancel_event=cancel_event)
        self._context=ssl.create_default_context()

    def connect(self):
        super().connect()
        if self.cancel_event and self.cancel_event.is_set():
            self.close()
            raise AIRequestCancelled("Запрос ИИ отменён.")
        raw=self.sock
        try:
            self.sock=self._context.wrap_socket(raw,server_hostname=self.host,do_handshake_on_connect=False)
            self.sock.setblocking(False)
        except Exception:
            raw.close(); self.sock=None
            raise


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
        raise RuntimeError(f"Для {config['label']} не настроен ключ доступа. Откройте настройки ИИ.")
    if not model:
        raise RuntimeError("Укажите точный идентификатор модели в настройках ИИ.")
    if not base_url:
        raise RuntimeError("Укажите адрес совместимого сервиса в настройках ИИ.")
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
        self._cancel_event = None
        self._connection_lock = threading.Lock()
        self._active_connection = None
        if self.base_url.endswith("/chat/completions"):
            self.endpoint = self.base_url
        else:
            self.endpoint = self.base_url + "/chat/completions"

    def set_cancel_event(self, event):
        self._cancel_event = event

    def cancel(self):
        if self._cancel_event:
            self._cancel_event.set()
        with self._connection_lock:
            connection = self._active_connection
        if connection:
            sock = getattr(connection, "sock", None)
            if sock:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            connection.close()

    def close(self):
        with self._connection_lock:
            connection = self._active_connection
        if connection:
            connection.close()

    def _request(self, messages, *, max_tokens=1000, json_mode=False):
        body = {"model": self.model, "messages": messages}
        if self.provider == "openai":
            body["max_completion_tokens"] = int(max_tokens)
        else:
            body["max_tokens"] = int(max_tokens)
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            target = urlsplit(self.endpoint)
            port = target.port
        except ValueError as exc:
            raise RuntimeError("Адрес сервиса ИИ указан неверно. Проверьте его в настройках.") from exc
        if (target.scheme not in {"http", "https"} or not target.hostname or
                target.username is not None or target.password is not None or
                any(char.isspace() for char in self.endpoint)):
            raise RuntimeError("Адрес сервиса ИИ указан неверно. Проверьте его в настройках.")
        connection_type = _CancelableHTTPSConnection if target.scheme == "https" else _CancelableHTTPConnection
        connection = connection_type(target.hostname,port,timeout=self.timeout,cancel_event=self._cancel_event)
        request_path = target.path or "/"
        if target.query:
            request_path += "?" + target.query
        request_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        last_error = None
        for attempt in range(3):
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.")
            if attempt:
                connection = connection_type(target.hostname,port,timeout=self.timeout,cancel_event=self._cancel_event)
            with self._connection_lock:
                self._active_connection = connection
            if self._cancel_event and self._cancel_event.is_set():
                self.cancel()
                raise AIRequestCancelled("Запрос ИИ отменён.")
            try:
                status,response_text=_cancellable_http_request(
                    connection,request_path,request_body,
                    {"Authorization":f"Bearer {self._api_key}","Content-Type":"application/json"},
                    self._cancel_event,self.timeout)
                if self._cancel_event and self._cancel_event.is_set():
                    raise AIRequestCancelled("Запрос ИИ отменён.")
                if status < 200 or status >= 300:
                    last_error = RuntimeError(f"HTTP {status}: {response_text[:2000]}")
                    if status not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                        raise last_error
                    raise _RetryableHTTPResponse(str(last_error))
                payload = json.loads(response_text)
                ensure_not_truncated(payload)
                choices=payload.get("choices")
                message=choices[0].get("message",{}) if isinstance(choices,list) and choices and isinstance(choices[0],dict) else {}
                refusal=message.get("refusal") if isinstance(message,dict) else None
                if refusal:
                    raise RuntimeError("Модель отказалась сформировать этот ответ. Измените формулировку запроса.")
                content=extract_response_text(payload)
                if not content.strip():
                    raise EmptyModelResponse("Модель завершила запрос без текста ответа.")
                if self._cancel_event and self._cancel_event.is_set():
                    raise AIRequestCancelled("Запрос ИИ отменён.")
                return content.strip()
            except _RetryableHTTPResponse as exc:
                last_error = exc
            except (http.client.HTTPException, TimeoutError, OSError) as exc:
                if self._cancel_event and self._cancel_event.is_set():
                    raise AIRequestCancelled("Запрос ИИ отменён.") from exc
                if isinstance(exc, ssl.SSLError):
                    raise
                last_error = exc
                if attempt == 2:
                    raise
            finally:
                with self._connection_lock:
                    if self._active_connection is connection:
                        self._active_connection = None
                connection.close()
            if last_error and attempt < 2:
                delay=.7 * (2 ** attempt)
                if self._cancel_event and self._cancel_event.wait(delay):
                    raise AIRequestCancelled("Запрос ИИ отменён.") from last_error
                if not self._cancel_event:time.sleep(delay)
        raise RuntimeError(str(last_error or "Неизвестная ошибка API"))


    def chat(self, prompt, history, system_instruction):
        started = time.monotonic(); started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            messages = [{"role": "system", "content": system_instruction}]
            messages.extend(_history_as_messages(history))
            messages.append({"role": "user", "content": prompt})
            answer = self._request(messages, max_tokens=2000)
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.")
            self._log("chat", started, started_at, "success")
            conversation = _history_as_messages(history)
            conversation.extend([{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}])
            return answer, conversation[-24:]
        except Exception as exc:
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.") from exc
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
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.")
            if on_stage: on_stage("PARSING")
            payload = parse_json_response(text)
            if not isinstance(payload, dict):
                raise ValueError("Ответ должен быть JSON-объектом, но получена другая структура.")
            generated = len(payload.get("questions", [])) if isinstance(payload.get("questions"), list) else 0
            self._log(operation, started, started_at, "success", generated=generated)
            return payload
        except Exception as exc:
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Запрос ИИ отменён.") from exc
            self._log(operation, started, started_at, "failed", exc)
            raise RuntimeError(_safe_compatible_error(exc, self._api_key)) from exc

    def check_connection(self):
        started = time.monotonic(); started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            self._request([{"role": "user", "content": "Reply with OK."}], max_tokens=16)
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Проверка ИИ отменена.")
            self._log("connection_check", started, started_at, "success", generated=1)
            return True
        except Exception as exc:
            if self._cancel_event and self._cancel_event.is_set():
                raise AIRequestCancelled("Проверка ИИ отменена.") from exc
            self._log("connection_check", started, started_at, "failed", exc)
            raise RuntimeError(_safe_compatible_error(exc, self._api_key)) from exc

    def _log(self, operation, started, started_at, status, exc=None, generated=0):
        record_ai_operation(operation=operation, model=f"{self.provider}:{self.model}", started_at=started_at,
                             duration_ms=(time.monotonic() - started) * 1000, status=status,
                             error_type=error_category(exc) if exc else None,
                             api_status=_http_status(exc) if exc else None,
                             generated=generated)


def _cancellable_http_request(connection,path,body,headers,cancel_event,timeout):
    """Send/read one HTTP response with short select intervals for prompt cancellation."""
    deadline=time.monotonic()+timeout
    connection.connect()
    sock=connection.sock
    if sock is None:raise OSError("HTTP connection did not create a socket")
    sock.setblocking(False)
    if isinstance(sock,ssl.SSLSocket):
        while True:
            _check_request_cancelled(cancel_event)
            try:
                sock.do_handshake();break
            except ssl.SSLWantReadError:_wait_request_socket(sock,False,cancel_event,deadline)
            except ssl.SSLWantWriteError:_wait_request_socket(sock,True,cancel_event,deadline)
    host=connection.host
    default_port=443 if isinstance(sock,ssl.SSLSocket) else 80
    if connection.port and connection.port!=default_port:host=f"{host}:{connection.port}"
    request_headers={"Host":host,"Content-Length":str(len(body)),"Connection":"close",**headers}
    request=(f"POST {path} HTTP/1.1\r\n"+"".join(f"{key}: {value}\r\n" for key,value in request_headers.items())+"\r\n").encode("ascii")+body
    offset=0
    while offset<len(request):
        _check_request_cancelled(cancel_event)
        try:offset+=sock.send(request[offset:])
        except (BlockingIOError,ssl.SSLWantWriteError):_wait_request_socket(sock,True,cancel_event,deadline)
        except ssl.SSLWantReadError:_wait_request_socket(sock,False,cancel_event,deadline)
        except OSError as exc:
            if cancel_event and cancel_event.is_set():raise AIRequestCancelled("Запрос ИИ отменён.") from exc
            raise
    received=bytearray();header_end=-1;expected_body=None
    while True:
        _check_request_cancelled(cancel_event)
        try:chunk=sock.recv(65536)
        except (BlockingIOError,ssl.SSLWantReadError):_wait_request_socket(sock,False,cancel_event,deadline);continue
        except ssl.SSLWantWriteError:_wait_request_socket(sock,True,cancel_event,deadline);continue
        except (OSError,ssl.SSLError) as exc:
            if cancel_event and cancel_event.is_set():raise AIRequestCancelled("Запрос ИИ отменён.") from exc
            raise
        if not chunk:break
        received.extend(chunk)
        if len(received)>8*1024*1024:raise RuntimeError("Ответ API превышает допустимый размер.")
        if header_end<0:
            marker=received.find(b"\r\n\r\n")
            if marker>=0:
                header_end=marker
                raw_headers=bytes(received[:marker]).decode("iso-8859-1")
                lines=raw_headers.split("\r\n")
                try:status=int(lines[0].split(" ",2)[1])
                except (IndexError,ValueError) as exc:raise RuntimeError("Некорректный HTTP-ответ API.") from exc
                parsed={}
                for line in lines[1:]:
                    if ":" in line:
                        key,value=line.split(":",1);parsed[key.strip().lower()]=value.strip()
                if parsed.get("content-length","").isdigit():expected_body=int(parsed["content-length"])
                if expected_body is not None and len(received)>=header_end+4+expected_body:break
        elif expected_body is not None and len(received)>=header_end+4+expected_body:break
    if header_end<0:raise RuntimeError("API закрыл соединение до отправки HTTP-заголовков.")
    payload=bytes(received[header_end+4:])
    if expected_body is not None:payload=payload[:expected_body]
    elif "transfer-encoding: chunked" in raw_headers.casefold():payload=_decode_chunked_body(payload)
    return status,payload.decode("utf-8",errors="replace")


def _check_request_cancelled(cancel_event):
    if cancel_event and cancel_event.is_set():raise AIRequestCancelled("Запрос ИИ отменён.")


def _wait_request_socket(sock,writable,cancel_event,deadline):
    while True:
        _check_request_cancelled(cancel_event)
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError("AI request timed out")
        try:
            readable,writeable,_=select.select([sock] if not writable else [],[sock] if writable else [],[sock],min(.1,remaining))
        except (OSError,ValueError) as exc:
            if cancel_event and cancel_event.is_set():raise AIRequestCancelled("Запрос ИИ отменён.") from exc
            raise
        if readable or writeable:return


def _decode_chunked_body(payload):
    decoded=bytearray();offset=0
    while offset<len(payload):
        end=payload.find(b"\r\n",offset)
        if end<0:break
        try:size=int(payload[offset:end].split(b";",1)[0].strip(),16)
        except ValueError:raise RuntimeError("Некорректный chunked HTTP-ответ API.")
        offset=end+2
        if size==0:break
        if offset+size>len(payload):break
        decoded.extend(payload[offset:offset+size]);offset+=size+2
    return bytes(decoded)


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
    if isinstance(exc, (EmptyModelResponse,)) or type(exc).__name__ in {"TruncatedModelResponse", "InvalidModelJSON"}:
        return str(exc)
    text = str(exc).replace(api_key, "[ключ скрыт]") if api_key else str(exc)
    lowered = text.casefold()
    status = _http_status(exc)
    if "proxy" in lowered and any(token in lowered for token in ("tunnel", "connect", "ssl", "error")):
        return "Ошибка сетевого прокси при соединении с сервисом ИИ. Этот клиент использует прямое соединение и не читает системные настройки прокси."
    if status in (401, 403): return "ИИ отклонил доступ. Проверьте ключ и выбранную модель в настройках."
    if status == 402: return "Провайдер сообщил о проблеме с оплатой или балансом аккаунта."
    if status == 404: return "Не удалось найти сервис или модель. Проверьте подключение и выбранную модель."
    if status == 429: return "Провайдер ограничил число запросов. Повторите позже или проверьте доступный лимит."
    if status in (500, 502, 503, 504): return "Сервис ИИ временно недоступен. Попробуйте повторить запрос позже."
    if isinstance(exc, (ssl.SSLError,)) or "wrong_version_number" in lowered or "ssl:" in lowered:
        return "Не удалось защитить соединение с сервисом ИИ. Проверьте адрес и тип защищённого соединения."
    if isinstance(exc, socket.gaierror): return "Не удалось найти сервер по указанному адресу. Проверьте адрес и подключение к интернету."
    if isinstance(exc, (http.client.InvalidURL, http.client.RemoteDisconnected)):
        return "Не удалось связаться с сервисом ИИ. Проверьте адрес подключения и повторите попытку."
    if isinstance(exc, (ConnectionError, OSError)):
        return "Не удалось установить соединение с сервисом ИИ. Проверьте подключение и настройки сети."
    if "timed out" in lowered or "timeout" in lowered: return "Истекло время ожидания ответа ИИ. Проверьте соединение или повторите запрос позже."
    if isinstance(exc, json.JSONDecodeError): return "Модель вернула ответ, который не удалось разобрать как JSON. Повторите запрос или выберите другую модель."
    if isinstance(exc, json.JSONDecodeError):
        return "Не удалось обработать ответ ИИ. Повторите запрос или выберите другую модель."
    return "Не удалось получить ответ от ИИ. Проверьте подключение и настройки модели, затем попробуйте ещё раз."

"""Safe Russian messages for expected user-facing failures.

Technical exceptions should still be logged by callers; only this presentation
layer converts them into short actions a learner can understand.
"""
from __future__ import annotations

import socket
import re
from urllib.error import URLError


def user_error_message(error: object, fallback: str = "Произошла непредвиденная ошибка. Попробуйте позже.") -> str:
    text = str(error or "").casefold()
    code = str(getattr(error, "code", "") or "").casefold()
    status = getattr(error, "status_code", getattr(error, "status", None))
    name = type(error).__name__.casefold()
    joined = f"{code} {text} {name}"
    if status is None:
        status_match = re.search(r"\b(?:http\s*)?(401|403|404|408|429|500|502|503|504)\b", joined)
        if status_match:
            status = int(status_match.group(1))
    if isinstance(error, (TimeoutError, socket.timeout)) or "timeout" in joined or "timed out" in joined:
        return "Сервер долго не отвечает. Проверьте интернет и попробуйте ещё раз."
    if any(token in joined for token in ("ssl", "tls", "certificate verify failed", "wrong_version_number")):
        return "Не удалось защитить соединение с сервисом. Проверьте подключение и повторите попытку."
    if isinstance(error, (ConnectionError, URLError, socket.gaierror)) or any(x in joined for x in ("connection refused", "name resolution", "network error", "network is unreachable", "failed to establish", "failed to fetch", "networkerror")):
        return "Нет соединения с сервером. Проверьте интернет; локальный прогресс сохранён."
    if any(x in joined for x in ("invalid login", "invalid_credentials", "invalid password", "wrong password", "bad credentials")):
        return "Неверный логин или пароль. Проверьте данные и попробуйте ещё раз."
    if any(x in joined for x in ("email already", "email_exists", "user already registered", "user_already_exists")):
        return "Этот Email уже зарегистрирован. Войдите или восстановите пароль."
    if any(x in joined for x in ("invalid email", "email address is invalid")):
        return "Введите корректный Email."
    if any(x in joined for x in ("weak password", "weak_password", "password too short", "password should be at least")):
        return "Пароль слишком простой. Используйте не менее 8 символов."
    if any(x in joined for x in ("passwords do not match", "password mismatch")):
        return "Пароли не совпадают. Проверьте оба поля."
    if "user not found" in joined or "user_not_found" in joined:
        return "Пользователь не найден. Проверьте Email или зарегистрируйтесь."
    if "email not confirmed" in joined or "email_not_confirmed" in joined:
        return "Подтвердите электронную почту по ссылке из письма."
    if any(token in joined for token in ("user_banned", "user banned", "account suspended")):
        return "Аккаунт временно заблокирован. Обратитесь в поддержку."
    if any(token in joined for token in ("otp_expired", "token has expired")):
        return "Срок действия кода истёк. Запросите новый код."
    if "too many" in joined or "rate limit" in joined or "rate_limit" in joined or status == 429:
        return "Слишком много попыток. Подождите немного и попробуйте снова."
    if any(x in joined for x in ("unauthorized", "authentication required", "missing authorization")) and not any(x in joined for x in ("session expired", "jwt expired", "invalid token")):
        return "Необходимо войти в аккаунт, чтобы продолжить."
    if ("session" in joined and any(x in joined for x in ("expired", "invalid", "unauthorized"))) or any(x in joined for x in ("jwt expired", "invalid token", "session_not_found", "refresh_token_not_found")) or status == 401:
        return "Ваша сессия истекла. Войдите снова."
    if "forbidden" in joined or "permission_denied" in joined or status == 403:
        return "У вас недостаточно прав для этого действия."
    if status == 404 or "route_not_found" in joined:
        return "Не удалось найти запрошенные данные. Обновите сведения и попробуйте ещё раз."
    if "database_schema_outdated" in joined:
        return "Сервис временно недоступен. Попробуйте позже или обратитесь к администратору."
    if any(x in joined for x in ("programmingerror", "sqlalchemy", "sqlstate", "database error", "operationalerror")):
        return "Не удалось получить данные. Попробуйте позже; если ошибка повторится, сообщите администратору."
    if "internal server error" in joined:
        return "Сервис временно недоступен. Попробуйте позже."
    if any(token in joined for token in ("database_schema_outdated", "database schema", "missing column")):
        return "Сервис временно недоступен. Попробуйте позже или обратитесь к администратору."
    if any(token in joined for token in ("route_not_found", "api route", "endpoint not found")):
        return "Запрошенная функция временно недоступна. Обновите приложение или обратитесь к администратору."
    try:
        server_failure = status is not None and int(status) >= 500
    except (TypeError, ValueError):
        server_failure = False
    if server_failure:
        return "Сервис временно недоступен. Попробуйте позже."
    if any(x in joined for x in ("json", "response was empty", "empty response")):
        return "Сервис не вернул содержимое. Попробуйте ещё раз."
    # Keep authored Russian validation messages; never expose unknown exception text.
    technical = ("traceback", "exception", "attributeerror", "sqlite", "sqlstate", "postgres", "sqlalchemy", "select ", "insert ", "sql", "supabase", "api", "endpoint", "http ", "url", "winerror", "database_schema_outdated", "invalid_credentials", "invalid_api_key", "permission_denied", "resource_exhausted", "internal_error", "max_tokens", "model_not_found", "failed to", "\n")
    if any(token in joined for token in technical) or re.search(r"\b(?:HTTP\s*)?\d{3}\b", joined):
        return fallback
    if any("а" <= char.casefold() <= "я" or char.casefold() == "ё" for char in text) and not any(x in joined for x in technical):
        return str(error)
    return fallback

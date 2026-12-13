import socket

import pytest

from core.user_messages import user_error_message


@pytest.mark.parametrize(("error", "expected"), [
    (RuntimeError("Invalid login credentials"), "Неверный логин или пароль"),
    (RuntimeError("email_exists"), "Этот Email уже зарегистрирован"),
    (RuntimeError("weak_password"), "Пароль слишком простой"),
    (RuntimeError("invalid email"), "Введите корректный Email"),
    (RuntimeError("passwords do not match"), "Пароли не совпадают"),
    (RuntimeError("User not found"), "Пользователь не найден"),
    (RuntimeError("Email not confirmed"), "Подтвердите электронную почту"),
    (RuntimeError("Session expired"), "сессия истекла"),
    (ConnectionError("Network error: Failed to fetch"), "Нет соединения с сервером"),
    (TimeoutError("Request timeout"), "долго не отвечает"),
    (RuntimeError("Internal server error"), "временно недоступен"),
    (RuntimeError("Database error SQLSTATE 42703"), "Не удалось получить данные"),
    (RuntimeError("Traceback: raw SQL and secret"), "непредвиденная ошибка"),
    (RuntimeError("Не удалось открыть: sqlite3.Row has no attribute get"), "непредвиденная ошибка"),
    (RuntimeError("database_schema_outdated"), "Сервис временно недоступен"),
    (RuntimeError("Не удалось получить профиль: database_schema_outdated"), "Сервис временно недоступен"),
    (RuntimeError("Не удалось: HTTP 503 response contains internal detail"), "временно недоступен"),
])
def test_user_error_message_is_localized_and_does_not_expose_internal_details(error, expected):
    result = user_error_message(error)
    assert expected.casefold() in result.casefold()
    assert "SQLSTATE" not in result
    assert "Traceback" not in result
    assert "database_schema_outdated" not in result


def test_socket_timeout_gets_actionable_russian_message():
    assert "долго не отвечает" in user_error_message(socket.timeout())


def test_auth_status_codes_are_localized():
    class ApiError(Exception):
        status_code = 401
    assert "Необходимо войти" in user_error_message(ApiError("Unauthorized"))


def test_missing_route_and_permission_codes_are_localized():
    class MissingRoute(Exception):
        status_code = 404
    assert "Не удалось найти" in user_error_message(MissingRoute("route_not_found"))
    assert "недостаточно прав" in user_error_message(RuntimeError("permission_denied"))
    assert "Необходимо войти" in user_error_message(RuntimeError("Unauthorized"))

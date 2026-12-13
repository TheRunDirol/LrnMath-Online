const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const context = { window: {} };
vm.runInNewContext(fs.readFileSync("website/static/js/error-messages.js", "utf8"), context);
const message = context.window.LrnMathErrors.message;

const cases = [
  ["Invalid login credentials", /Неверный логин или пароль/],
  ["User not found", /Пользователь не найден/],
  ["Email not confirmed", /Подтвердите электронную почту/],
  ["Invalid email", /корректный Email/],
  ["Email already registered", /уже зарегистрирован/],
  ["email_exists", /уже зарегистрирован/],
  ["Password too short", /не менее 8 символов/],
  ["Passwords do not match", /Пароли не совпадают/],
  ["Weak password", /Пароль слишком простой/],
  ["weak_password", /Пароль слишком простой/],
  ["Too many requests", /Слишком много попыток/],
  [{ name: "AbortError" }, /Сервер долго не отвечает/],
  ["Failed to fetch", /Ошибка соединения/],
  [{ status: 503, message: "database_schema_outdated" }, /Сервис временно недоступен/],
  [{ status: 401 }, /сессия истекла/],
  [{ status: 403 }, /недостаточно прав/],
  [{ status: 404, message: "route_not_found" }, /Не удалось найти запрошенные данные/],
  [{ message: "Не удалось получить профиль: database_schema_outdated" }, /Сервис временно недоступен/],
  [{ message: "Не удалось выполнить запрос: HTTP 503 SQLSTATE 42703" }, /Не удалось получить данные/],
  ["Traceback (most recent call last): SECRET", /непредвиденная ошибка/],
];

for (const [input, expected] of cases) {
  test(`maps ${typeof input === "string" ? input : JSON.stringify(input)}`, () => {
    const result = message(typeof input === "string" ? { message: input } : input);
    assert.match(result, expected);
    assert.doesNotMatch(result, /invalid_credentials|database_schema_outdated|Traceback|SECRET|\b503\b/);
  });
}

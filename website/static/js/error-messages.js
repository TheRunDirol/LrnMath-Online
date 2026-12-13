(() => {
  const dictionary = [
    [/invalid login credentials|invalid login|invalid_credentials/i, "Неверный логин или пароль. Проверьте данные и попробуйте ещё раз."],
    [/email already|email_exists|user already registered|user_already_exists/i, "Этот Email уже зарегистрирован. Войдите или восстановите пароль."],
    [/invalid email|email address is invalid/i, "Введите корректный Email."],
    [/weak password|weak_password|password too short|password should be at least/i, "Пароль слишком простой. Используйте не менее 8 символов."],
    [/passwords? do not match|password mismatch/i, "Пароли не совпадают. Проверьте оба поля."],
    [/user not found|user_not_found/i, "Пользователь не найден. Проверьте Email или зарегистрируйтесь."],
    [/email not confirmed|email_not_confirmed/i, "Подтвердите электронную почту по ссылке из письма."],
    [/user_banned|user banned|account suspended/i, "Аккаунт временно заблокирован. Обратитесь в поддержку."],
    [/email already (?:registered|exists)|user already registered|already registered/i, "Этот Email уже зарегистрирован. Войдите или восстановите пароль."],
    [/password too short|weak password|password should be at least|weak_password/i, "Пароль слишком простой. Используйте не менее 8 символов, заглавные и строчные буквы и цифру."],
    [/passwords? do not match|password mismatch/i, "Пароли не совпадают. Проверьте оба поля."],
    [/invalid email|email address is invalid/i, "Введите корректный Email."],
    [/too many requests|rate.?limit|too_many_requests/i, "Слишком много попыток. Подождите немного и попробуйте снова."],
    [/otp_expired|token has expired/i, "Срок действия кода истёк. Запросите новый код."],
    [/session expired|jwt expired|token is expired|invalid token|session_not_found|refresh_token_not_found/i, "Ваша сессия истекла. Войдите снова."],
    [/unauthorized|authentication required|missing authorization/i, "Необходимо войти в аккаунт, чтобы продолжить."],
    [/forbidden|insufficient permissions/i, "У вас недостаточно прав для этого действия."],
    [/database_schema_outdated/i, "Сервис временно недоступен. Попробуйте позже или обратитесь к администратору."],
    [/42703|database error|programmingerror|sqlalchemy|sqlstate|postgres|sqlite|relation .* does not exist|column .* does not exist/i, "Не удалось получить данные. Попробуйте позже; если проблема повторится, сообщите администратору."],
    [/networkerror|network error|failed to fetch|network request failed|connection error|connection refused|name resolution/i, "Ошибка соединения. Проверьте интернет и попробуйте снова."],
    [/timeout|timed out|aborterror/i, "Сервер долго не отвечает. Проверьте соединение и попробуйте ещё раз."],
    [/internal server error|internal_error|\b500\b/i, "Внутренняя ошибка сервера. Попробуйте позже."],
    [/upload failed|storage error/i, "Не удалось загрузить файл. Проверьте соединение и попробуйте ещё раз."],
  ];
  function message(error, fallback = "Произошла непредвиденная ошибка. Попробуйте позже.") {
    if (error?.name === "AbortError" || error?.name === "TimeoutError") return "Сервер долго не отвечает. Проверьте соединение и попробуйте ещё раз.";
    const raw = String(error?.code || "") + " " + String(error?.message || error || "");
    for (const [pattern, localized] of dictionary) if (pattern.test(raw)) return localized;
    const status = Number(error?.status ?? error?.status_code);
    if (status === 401) return "Ваша сессия истекла. Войдите снова.";
    if (status === 403) return "У вас недостаточно прав для этого действия.";
    if (status === 404) return "Не удалось найти запрошенные данные. Обновите страницу и попробуйте снова.";
    if (status === 429) return "Слишком много попыток. Подождите немного и попробуйте снова.";
    if (status === 408 || status === 504) return "Сервер долго не отвечает. Проверьте соединение и попробуйте позже.";
    if (status >= 500) return "Внутренняя ошибка сервера. Попробуйте позже.";
    // Preserve explicit Russian validation/business messages from our API, but
    // never expose an unknown English exception or a raw technical code.
    if (/[А-Яа-яЁё]/.test(error?.message || "") && !/(?:SQLSTATE|\b\d{5}\b|traceback|exception|postgres|supabase|sqlite|sqlalchemy|\bselect\b|\binsert\b|\bupdate\b|\bdelete\b|\btable\b|\bcolumn\b|\bconstraint\b|\bHTTP\b|\bError\b|\bException\b|\bAPI\b)/i.test(error.message)) return error.message;
    return fallback;
  }
  window.LrnMathErrors = Object.freeze({ message });
})();

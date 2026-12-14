(() => {
  const $ = (selector) => document.querySelector(selector);
  const cfg = window.LRNMATH_CONFIG || {};
  const form = $("#register-form");
  const status = $("#register-status");
  const userStatus = $("#username-status");
  const submit = $("#create-account");
  const dialog = $("#otp-modal");
  const otpForm = $("#otp-form");
  const otpFields = [...document.querySelectorAll("#otp-code-fields input")];
  const resendButton = $("#otp-resend");
  const resumeButton = $("#resume-confirmation");
  const pendingEmailKey = "lrnmath_pending_email";
  const resendAtKey = "lrnmath_otp_resend_at";
  const usernamePattern = /^[A-Za-z0-9_.-]{3,32}$/;
  let client = null;
  let availabilityTimer = null;
  let countdownTimer = null;
  let busy = false;

  function message(node, text, error = false) {
    if (!node) return;
    node.textContent = text || "";
    node.classList.toggle("error", error);
  }

  function logError(stage, error) {
    const safeMessage = String(error?.message || error || "Ошибка запроса")
      .replace(/\b(?:sb_secret_[A-Za-z0-9_-]+|eyJ[A-Za-z0-9_.-]+)\b/g, "[REDACTED]")
      .slice(0, 240);
    console.error("[LrnMath registration]", {
      stage,
      name: error?.name || "Error",
      status: error?.status || null,
      code: error?.code || null,
      message: safeMessage,
    });
  }

  function passwordValid(value) {
    return value.length >= 8 && /[a-z]/.test(value) && /[A-Z]/.test(value) && /[0-9]/.test(value);
  }

  function setBusy(value) {
    busy = value;
    $("#otp-submit").disabled = value;
    resendButton.disabled = value || remainingCooldown() > 0;
    otpFields.forEach((field) => { field.disabled = value; });
  }

  function remainingCooldown() {
    const expiresAt = Number(sessionStorage.getItem(resendAtKey) || 0);
    return Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000));
  }

  function startCooldown(seconds = 60) {
    sessionStorage.setItem(resendAtKey, String(Date.now() + seconds * 1000));
    clearInterval(countdownTimer);
    const timerLabel = $("#otp-resend-timer");
    const tick = () => {
      const remaining = remainingCooldown();
      if (remaining <= 0) {
        clearInterval(countdownTimer);
        sessionStorage.removeItem(resendAtKey);
        timerLabel.textContent = "Код можно отправить повторно.";
        resendButton.disabled = busy;
        return;
      }
      timerLabel.textContent = `Повторная отправка через ${remaining} сек.`;
      resendButton.disabled = true;
    };
    tick();
    countdownTimer = setInterval(tick, 500);
  }

  function restoreCooldown() {
    const remaining = remainingCooldown();
    if (remaining > 0) startCooldown(remaining);
    else {
      $("#otp-resend-timer").textContent = "Код можно отправить повторно.";
      resendButton.disabled = false;
    }
  }

  function openOtpModal(email) {
    if (!email || !dialog || !client) return;
    $("#otp-modal-email").textContent = email;
    resumeButton.hidden = true;
    message($("#otp-status"), "");
    if (!dialog.open) dialog.showModal();
    restoreCooldown();
    otpFields[0]?.focus();
  }

  function closeOtpModal() {
    if (dialog.open) dialog.close();
  }

  function beginOnboarding(session) {
    closeOtpModal();
    sessionStorage.removeItem(pendingEmailKey);
    sessionStorage.removeItem(resendAtKey);
    message(status, session
      ? "Email подтверждён. Переходим к настройке профиля…"
      : "Email подтверждён. Войдите, чтобы продолжить настройку профиля.");
    window.setTimeout(() => {
      location.replace(session ? "/login#account" : "/login?email_confirmed=1");
    }, 350);
  }

  if (!cfg.authConfigured || !cfg.supabaseUrl || !cfg.supabasePublishableKey || !window.supabase) {
    const cause = !cfg.authConfigured || !cfg.supabaseUrl || !cfg.supabasePublishableKey
      ? "supabase_public_configuration_missing"
      : "supabase_browser_sdk_missing";
    console.error("[LrnMath registration] initialization failed", {
      cause,
      authConfigured: Boolean(cfg.authConfigured),
      urlPresent: Boolean(cfg.supabaseUrl),
      publishableKeyPresent: Boolean(cfg.supabasePublishableKey),
      sdkPresent: Boolean(window.supabase),
    });
    message(status, cause === "supabase_browser_sdk_missing"
      ? "Не загрузился модуль авторизации. Проверьте подключение и обновите страницу."
      : "Авторизация не настроена на сервере. Обратитесь к администратору.", true);
    submit.disabled = true;
    resumeButton.hidden = true;
    return;
  }

  if (!cfg.backendConfigured) {
    console.error("[LrnMath registration] backend configuration incomplete", { backendConfigured: false });
    message(status, "Сервис регистрации не подключён к базе данных. Обратитесь к администратору.", true);
    submit.disabled = true;
    resumeButton.hidden = true;
    return;
  }

  client = window.supabase.createClient(cfg.supabaseUrl, cfg.supabasePublishableKey, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "pkce" },
  });
  window.lrnMathAuthClient = client;

  $("#reg-username").addEventListener("input", () => {
    clearTimeout(availabilityTimer);
    const username = $("#reg-username").value.trim();
    if (!username) return message(userStatus, "");
    if (!usernamePattern.test(username)) {
      message(userStatus, "Никнейм должен содержать 3–32 латинские буквы, цифры или символы . _ -.", true);
      return;
    }
    message(userStatus, "Проверяем доступность…");
    availabilityTimer = setTimeout(async () => {
      try {
        const response = await fetch(`/api/v1/auth/username-availability?username=${encodeURIComponent(username)}`);
        const data = await response.json();
        if (!response.ok) throw Object.assign(new Error(data.error || response.statusText), { status: response.status, code: data.code });
        message(userStatus, data.available ? "Никнейм свободен." : "Этот никнейм уже занят.", !data.available);
      } catch (error) {
        logError("username_availability", error);
        message(userStatus, error.message || "Не удалось проверить никнейм.", true);
      }
    }, 300);
  });

  otpFields.forEach((field, index) => {
    field.addEventListener("input", () => {
      field.value = field.value.replace(/\D/g, "").slice(-1);
      if (field.value && otpFields[index + 1]) otpFields[index + 1].focus();
    });
    field.addEventListener("keydown", (event) => {
      if (event.key === "Backspace" && !field.value && otpFields[index - 1]) otpFields[index - 1].focus();
      if (event.key === "ArrowLeft" && otpFields[index - 1]) otpFields[index - 1].focus();
      if (event.key === "ArrowRight" && otpFields[index + 1]) otpFields[index + 1].focus();
    });
    field.addEventListener("paste", (event) => {
      const digits = (event.clipboardData?.getData("text") || "").replace(/\D/g, "").slice(0, 6);
      if (!digits) return;
      event.preventDefault();
      otpFields.forEach((input, cell) => { input.value = digits[cell] || ""; });
      otpFields[Math.min(digits.length, 5)].focus();
    });
  });

  $("#otp-close").addEventListener("click", closeOtpModal);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeOtpModal();
  });
  dialog.addEventListener("close", () => {
    resumeButton.hidden = !sessionStorage.getItem(pendingEmailKey);
  });
  resumeButton.addEventListener("click", () => openOtpModal(sessionStorage.getItem(pendingEmailKey)));

  otpForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = sessionStorage.getItem(pendingEmailKey);
    const token = otpFields.map((field) => field.value).join("");
    if (!email) {
      message($("#otp-status"), "Не найден адрес незавершённой регистрации. Начните регистрацию заново.", true);
      return;
    }
    if (!/^\d{6}$/.test(token)) {
      message($("#otp-status"), "Введите все шесть цифр из письма.", true);
      return;
    }
    setBusy(true);
    message($("#otp-status"), "Проверяем код…");
    try {
      const { data, error } = await client.auth.verifyOtp({ email, token, type: "signup" });
      if (error) throw error;
      if (!data?.user?.id) throw new Error("Supabase не подтвердил пользователя.");
      if (data.session?.access_token) fetch("/api/v1/analytics/event", {method:"POST",headers:{Authorization:`Bearer ${data.session.access_token}`,"Content-Type":"application/json"},body:JSON.stringify({event_type:"registration",event_key:crypto.randomUUID()}),keepalive:true}).catch(()=>{});
      beginOnboarding(data.session || null);
    } catch (error) {
      logError("verify_signup_otp", error);
      const raw = String(error.message || "").toLowerCase();
      const safeMessage = /expired|invalid|otp|token/.test(raw)
        ? "Код неверный или срок его действия истёк. Проверьте письмо или запросите новый код."
        : error.message || "Не удалось подтвердить email. Попробуйте ещё раз.";
      message($("#otp-status"), safeMessage, true);
      otpFields.forEach((field) => { field.value = ""; });
      otpFields[0].focus();
    } finally {
      setBusy(false);
    }
  });

  resendButton.addEventListener("click", async () => {
    const email = sessionStorage.getItem(pendingEmailKey);
    if (!email || busy || remainingCooldown() > 0) return;
    resendButton.disabled = true;
    message($("#otp-status"), "Отправляем новый код…");
    try {
      const { error } = await client.auth.resend({ type: "signup", email });
      if (error) throw error;
      message($("#otp-status"), "Новый код отправлен. Проверьте входящие и папку «Спам».");
      startCooldown(60);
    } catch (error) {
      logError("resend_signup_otp", error);
      const raw = String(error.message || "").toLowerCase();
      message($("#otp-status"), /rate|too many|429/.test(raw)
        ? "Слишком много запросов. Подождите немного и попробуйте снова."
        : error.message || "Не удалось отправить код. Проверьте почту и настройки доставки.", true);
      resendButton.disabled = false;
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    message(status, "");
    const pendingEmail = sessionStorage.getItem(pendingEmailKey);
    if (pendingEmail) {
      openOtpModal(pendingEmail);
      return;
    }

    const username = $("#reg-username").value.trim();
    const email = $("#reg-email").value.trim();
    const countryCode = $("#reg-country").value;
    const password = $("#reg-password").value;
    const confirmPassword = $("#reg-confirm").value;
    if (!usernamePattern.test(username)) return message(status, "Проверьте формат никнейма.", true);
    if (!email || !$("#reg-email").checkValidity()) return message(status, "Введите корректный email.", true);
    if (!countryCode) return message(status, "Выберите страну из списка.", true);
    if (!$("#reg-consent")?.checked) return message(status, "Подтвердите согласие на создание аккаунта и хранение данных.", true);
    if (!passwordValid(password)) return message(status, "Пароль должен содержать не менее 8 символов, строчные и заглавные буквы и цифру.", true);
    if (password !== confirmPassword) return message(status, "Пароли не совпадают.", true);

    submit.disabled = true;
    submit.textContent = "Создаём аккаунт…";
    message(status, "Проверяем никнейм…");
    let stage = "username_availability";
    try {
      const check = await fetch(`/api/v1/auth/username-availability?username=${encodeURIComponent(username)}`);
      const availability = await check.json();
      if (!check.ok) throw Object.assign(new Error(availability.error || "Не удалось проверить никнейм."), { status: check.status, code: availability.code });
      if (!availability.available) throw new Error("Этот никнейм уже занят.");

      stage = "supabase_signup";
      const redirectTo = new URL("/confirm-email", location.origin).toString();
      const { data, error } = await client.auth.signUp({
        email,
        password,
        options: { data: { username, country_code: countryCode }, emailRedirectTo: redirectTo },
      });
      if (error) throw error;
      if (!data?.user) throw new Error("Supabase не вернул созданного пользователя.");
      if (Array.isArray(data.user.identities) && data.user.identities.length === 0) {
        message(status, "Не удалось создать новый аккаунт для этого адреса. Если вы уже регистрировались, войдите или восстановите пароль.", true);
        return;
      }
      if (data.session) {
        await client.auth.signOut();
        throw Object.assign(new Error("Регистрация не завершена: в Supabase отключено подтверждение email."), { code: "email_confirmation_disabled" });
      }

      sessionStorage.setItem(pendingEmailKey, email);
      message(status, "Код подтверждения отправлен на вашу почту.");
      openOtpModal(email);
      startCooldown(60);
    } catch (error) {
      logError(stage, error);
      const raw = String(error.message || "");
      message(status, /already|registered|exists/i.test(raw)
        ? "Аккаунт с этим email уже существует. Войдите или восстановите пароль."
        : error.message || "Не удалось создать аккаунт. Попробуйте ещё раз.", true);
    } finally {
      submit.disabled = false;
      submit.textContent = "Создать аккаунт";
    }
  });

  const pendingEmail = sessionStorage.getItem(pendingEmailKey);
  if (pendingEmail) {
    $("#reg-email").value = pendingEmail;
    message(status, "У вас есть незавершённое подтверждение email.");
    openOtpModal(pendingEmail);
  }
})();

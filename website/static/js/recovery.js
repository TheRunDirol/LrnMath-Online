(() => {
  const $ = (selector) => document.querySelector(selector);
  const dialog = $("#recovery-dialog");
  if (!dialog) return;
  const emailForm = $("#recovery-email-form"), codeStep = $("#recovery-code-step"), passwordForm = $("#recovery-password-form");
  const status = $("#recovery-status"), sendButton = $("#recovery-send"), resendButton = $("#recovery-resend");
  const inputs = [...document.querySelectorAll("#recovery-otp input")];
  let email = "", recoveryVerified = false, cooldown = 0, cooldownTimer = null, verifyFailures = 0;
  const say = (text, error = false) => { status.textContent = text; status.classList.toggle("error", error); };
  function open() { dialog.showModal(); $("#recovery-email").focus(); }
  function close() { dialog.close(); }
  function startCooldown(seconds = 60) {
    clearInterval(cooldownTimer); cooldown = seconds; resendButton.disabled = true;
    const tick = () => { resendButton.textContent = cooldown ? `Отправить код повторно · ${cooldown} с` : "Отправить код повторно"; if (cooldown <= 0) { clearInterval(cooldownTimer); resendButton.disabled = false; return; } cooldown--; };
    tick(); cooldownTimer = setInterval(tick, 1000);
  }
  function otp() { return inputs.map(x => x.value).join(""); }
  for (let i = 0; i < inputs.length; i++) {
    inputs[i].addEventListener("input", () => { inputs[i].value = inputs[i].value.replace(/\D/g, "").slice(-1); if (inputs[i].value && i < inputs.length - 1) inputs[i + 1].focus(); });
    inputs[i].addEventListener("keydown", event => { if (event.key === "Backspace" && !inputs[i].value && i) inputs[i - 1].focus(); if (event.key === "ArrowLeft" && i) inputs[i - 1].focus(); if (event.key === "ArrowRight" && i < inputs.length - 1) inputs[i + 1].focus(); });
    inputs[i].addEventListener("paste", event => { const value = event.clipboardData?.getData("text")?.replace(/\D/g, "").slice(0, 6); if (!value) return; event.preventDefault(); [...value].forEach((digit, n) => { if (inputs[n]) inputs[n].value = digit; }); inputs[Math.min(value.length, 5)].focus(); });
  }
  $("#open-password-recovery").addEventListener("click", event => { event.preventDefault(); open(); });
  $("#recovery-close").addEventListener("click", close);
  dialog.addEventListener("click", event => { if (event.target === dialog) close(); });
  document.addEventListener("keydown", event => { if (event.key === "Escape" && dialog.open && recoveryVerified) { event.preventDefault(); say("Сначала заверши смену пароля или обнови страницу, чтобы закрыть восстановление.", true); } });
  emailForm.addEventListener("submit", async event => {
    event.preventDefault(); const client = window.lrnMathAuthClient;
    if (!client) { say("Supabase Auth сейчас недоступен. Обнови страницу и попробуй снова.", true); return; }
    email = $("#recovery-email").value.trim(); sendButton.disabled = true; say("Отправляем код…");
    try {
      const { error } = await client.auth.resetPasswordForEmail(email, { redirectTo: `${location.origin}/login#forgot-password` });
      if (error) throw error;
      emailForm.hidden = true; codeStep.hidden = false; inputs[0].focus(); startCooldown();
      verifyFailures = 0; $("#recovery-verify").disabled = false;
      say("Если аккаунт с таким адресом существует, код отправлен. Проверь почту и папку «Спам».");
    } catch (error) { console.warn("[LrnMath recovery] request failed", { status: error?.status || null, code: error?.code || null }); say("Не удалось отправить код. Проверь подключение и попробуй позже.", true); }
    finally { sendButton.disabled = false; }
  });
  resendButton.addEventListener("click", async () => {
    if (cooldown > 0) return; const client = window.lrnMathAuthClient; if (!client) return;
    resendButton.disabled = true; say("Отправляем новый код…");
    try { const { error } = await client.auth.resetPasswordForEmail(email, { redirectTo: `${location.origin}/login#forgot-password` }); if (error) throw error; startCooldown(); verifyFailures = 0; $("#recovery-verify").disabled = false; inputs.forEach(input => input.value = ""); say("Если аккаунт существует, новый код отправлен. Предыдущий код мог стать недействительным."); }
    catch (error) { console.warn("[LrnMath recovery] resend failed", { status: error?.status || null, code: error?.code || null }); say("Не удалось отправить код. Попробуй позже.", true); resendButton.disabled = false; }
  });
  $("#recovery-verify").addEventListener("click", async () => {
    if (verifyFailures >= 5) { say("Попытки исчерпаны. Запросите новый код.", true); return; }
    const code = otp(); if (!/^\d{6}$/.test(code)) { say("Введи все 6 цифр из письма.", true); return; }
    const client = window.lrnMathAuthClient; if (!client) { say("Supabase Auth сейчас недоступен.", true); return; }
    const button = $("#recovery-verify"); button.disabled = true; say("Проверяем код…"); window.lrnMathRecoveryInProgress = true;
    try {
      const { data, error } = await client.auth.verifyOtp({ email, token: code, type: "recovery" });
      if (error) throw error; if (!data.session) throw new Error("Сессия восстановления не получена.");
      recoveryVerified = true; sessionStorage.setItem("lrnmath_recovery_pending", "1"); codeStep.hidden = true; passwordForm.hidden = false; $("#recovery-new-password").focus();
      say("Email подтверждён. Теперь задай новый пароль.");
    } catch (error) { verifyFailures++; window.lrnMathRecoveryInProgress = false; console.warn("[LrnMath recovery] OTP verification failed", { status: error?.status || null, code: error?.code || null }); say(verifyFailures >= 5 ? "Попытки исчерпаны. Запроси новый код." : "Код неверный или срок его действия истёк. Проверь код или запроси новый.", true); }
    finally { button.disabled = verifyFailures >= 5; }
  });
  passwordForm.addEventListener("submit", async event => {
    event.preventDefault(); if (!recoveryVerified) return;
    const password = $("#recovery-new-password").value, confirm = $("#recovery-confirm-password").value;
    if (password.length < 8 || !/[a-z]/.test(password) || !/[A-Z]/.test(password) || !/[0-9]/.test(password)) { say("Пароль должен содержать не менее 8 символов, строчные и заглавные буквы и цифру.", true); return; }
    if (password !== confirm) { say("Пароли не совпадают.", true); return; }
    const button = $("#recovery-update"), client = window.lrnMathAuthClient; button.disabled = true; say("Сохраняем новый пароль…");
    try {
      const { error } = await client.auth.updateUser({ password }); if (error) throw error;
      const signout = await client.auth.signOut({ scope: "local" }); if (signout.error) throw signout.error;
      window.lrnMathRecoveryInProgress = false; sessionStorage.removeItem("lrnmath_recovery_pending"); recoveryVerified = false; passwordForm.reset(); close();
      const loginStatus = $("#status"); if (loginStatus) { loginStatus.textContent = "Пароль изменён. Теперь войди с новым паролем."; loginStatus.classList.remove("error"); }
    } catch (error) { console.warn("[LrnMath recovery] password update failed", { status: error?.status || null, code: error?.code || null }); say("Не удалось сохранить пароль. Проверь требования Supabase и попробуй ещё раз.", true); }
    finally { button.disabled = false; }
  });
  if (window.lrnMathRecoveryInProgress) {
    const client = window.lrnMathAuthClient;
    client?.auth.getSession().then(({data}) => {
      if (data?.session) { email=data.session.user.email||""; recoveryVerified=true; emailForm.hidden=true; codeStep.hidden=true; passwordForm.hidden=false; say("Продолжи восстановление: задай новый пароль."); open(); $("#recovery-new-password").focus(); }
      else { sessionStorage.removeItem("lrnmath_recovery_pending"); window.lrnMathRecoveryInProgress=false; }
    }).catch(() => { sessionStorage.removeItem("lrnmath_recovery_pending"); window.lrnMathRecoveryInProgress=false; });
  } else if (location.hash === "#forgot-password") open();
})();

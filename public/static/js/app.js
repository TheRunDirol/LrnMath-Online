(() => {
  const $ = (selector) => document.querySelector(selector);
  window.lrnMathRecoveryInProgress = sessionStorage.getItem("lrnmath_recovery_pending") === "1";
  const config = window.LRNMATH_CONFIG || {};
  const authForm = $("#login-form");
  if (!authForm) return;
  let client = null, session = null, loading = false;
  const status = (text, error = false) => { const node = $("#status"); if (node) { node.textContent = text || ""; node.classList.toggle("error", error); } };
  function log(stage, error) {
    const message = String(error?.message || error || "Ошибка запроса").replace(/\b(?:sb_secret_[A-Za-z0-9_-]+|eyJ[A-Za-z0-9_.-]+)\b/g, "[REDACTED]").slice(0, 240);
    console.error("[LrnMath auth]", { stage, status: error?.status || null, code: error?.code || null, message });
  }
  async function api(path) {
    if (!session?.access_token) throw new Error("Сессия не найдена. Войдите снова.");
    const response = await fetch(`/api/v1${path}`, { headers: { Authorization: `Bearer ${session.access_token}` }, signal: AbortSignal.timeout(20000) });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw Object.assign(new Error(body.error || `Ошибка сервера (${response.status})`), { status: response.status, code: body.code });
    return body;
  }
  async function loadSession(current) {
    if (!current || loading) return;
    loading = true; session = current;
    const confirmed = current.user?.email_confirmed_at || current.user?.confirmed_at;
    if (!confirmed) { status("Подтверди email по ссылке из письма, затем войди снова.", true); loading = false; return; }
    status("Проверяем профиль…"); $("#login").disabled = true;
    try {
      const profile = await api("/me");
      if (!profile.onboarding_completed) {
        $("#login-panel").hidden = true; $("#auth").hidden = true; $("#account").hidden = false; $("#auth-main").classList.add("onboarding-active");
        window.dispatchEvent(new CustomEvent("lrn-profile-loaded", { detail: { profile, session } }));
      } else location.replace("/dashboard");
    } catch (error) {
      log("profile_load", error);
      const message = error.code === "database_schema_outdated"
        ? "Профиль не загрузился: схема облачной базы требует обновления. Обратитесь к администратору."
        : error.code === "jwt_key_service_unavailable"
          ? "Сервер временно не может проверить сессию. Попробуй ещё раз через минуту."
          : error.message || "Не удалось загрузить профиль. Проверь соединение.";
      status(message, true);
    } finally { $("#login").disabled = false; loading = false; }
  }
  document.querySelectorAll("[data-toggle]").forEach((button) => button.addEventListener("click", () => {
    const field = document.getElementById(button.dataset.toggle); if (!field) return;
    field.type = field.type === "password" ? "text" : "password";
    button.setAttribute("aria-label", field.type === "password" ? "Показать пароль" : "Скрыть пароль");
  }));
  if (!config.authConfigured || !config.supabaseUrl || !config.supabasePublishableKey || !window.supabase) {
    status("Авторизация пока недоступна: проверь конфигурацию Supabase.", true); $("#login").disabled = true; return;
  }
  const projectRef = new URL(config.supabaseUrl).hostname.split(".")[0], storageKey = `sb-${projectRef}-auth-token`;
  const localStore = window.localStorage, tabStore = window.sessionStorage;
  const remember = $("#remember");
  if (remember && !remember.checked && localStore.getItem(storageKey) && !tabStore.getItem(storageKey)) { tabStore.setItem(storageKey, localStore.getItem(storageKey)); localStore.removeItem(storageKey); }
  const authStorage = {
    getItem: async (key) => tabStore.getItem(key) || localStore.getItem(key),
    setItem: async (key, value) => { const target = remember?.checked === false ? tabStore : localStore; const other = target === tabStore ? localStore : tabStore; target.setItem(key, value); other.removeItem(key); },
    removeItem: async (key) => { tabStore.removeItem(key); localStore.removeItem(key); },
  };
  client = window.supabase.createClient(config.supabaseUrl, config.supabasePublishableKey, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, storage: authStorage } });
  window.lrnMathAuthClient = client;
  window.lrnMathApi = api;
  authForm.addEventListener("submit", async (event) => {
    event.preventDefault(); if (!authForm.reportValidity()) return;
    $("#login").disabled = true; status("Выполняется вход…");
    try {
      const { data, error } = await client.auth.signInWithPassword({ email: $("#email").value.trim(), password: $("#password").value });
      if (error) throw error;
      if (!data.session) throw new Error("Supabase не вернул сессию.");
      fetch("/api/v1/analytics/event", {method:"POST",headers:{Authorization:`Bearer ${data.session.access_token}`,"Content-Type":"application/json"},body:JSON.stringify({event_type:"login",event_key:crypto.randomUUID()}),keepalive:true}).catch(()=>{});
      await loadSession(data.session);
    } catch (error) { log("sign_in", error); status(error.message || "Не удалось войти. Проверь email и пароль.", true); }
    finally { $("#login").disabled = false; }
  });
  client.auth.onAuthStateChange((event, current) => {
    session = current;
    if (current && !window.lrnMathRecoveryInProgress && ["SIGNED_IN", "TOKEN_REFRESHED", "INITIAL_SESSION"].includes(event)) loadSession(current);
    if (!current && event === "SIGNED_OUT") { $("#account").hidden = true; $("#login-panel").hidden = false; $("#auth").hidden = false; $("#auth-main").classList.remove("onboarding-active"); status(""); }
  });
  client.auth.getSession().then(({ data, error }) => {
    if (error) { log("restore_session", error); status("Не удалось восстановить сессию. Войди снова.", true); return; }
    if (data.session) loadSession(data.session);
  }).catch((error) => { log("restore_session", error); status("Не удалось восстановить сессию. Обнови страницу.", true); });
})();

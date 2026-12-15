(async () => {
  const status = document.getElementById("oauth-status");
  const cfg = window.LRNMATH_CONFIG || {};
  const params = new URLSearchParams(location.search);
  const code = params.get("code");
  const authError = params.get("error");
  const language = (localStorage.getItem("lrnmath_language") || "ru").toLowerCase();
  const messages = {
    ru: ["Вход через Google отменён или отклонён. Попробуйте ещё раз.", "Не удалось завершить вход через Google. Вернитесь на страницу входа и повторите попытку."],
    kk: ["Google арқылы кіру тоқтатылды немесе қабылданбады. Қайта көріңіз.", "Google арқылы кіру аяқталмады. Кіру бетіне оралып, қайта көріңіз."],
    en: ["Google sign-in was cancelled or declined. Please try again.", "Could not complete Google sign-in. Return to the sign-in page and try again."],
  }[language] || ["Вход через Google отменён или отклонён. Попробуйте ещё раз.", "Не удалось завершить вход через Google. Вернитесь на страницу входа и повторите попытку."];
  const chrome = {
    ru: ["Вход через Google", "Завершаем вход…", "Вернуться к входу"],
    kk: ["Google арқылы кіру", "Кіру аяқталуда…", "Кіру бетіне оралу"],
    en: ["Google sign-in", "Completing sign-in…", "Return to sign-in"],
  }[language] || ["Вход через Google", "Завершаем вход…", "Вернуться к входу"];
  document.querySelector("h1").textContent = chrome[0];
  status.textContent = chrome[1];
  document.querySelector("main a").textContent = chrome[2];
  // Remove the one-use code from history before any API request or navigation.
  history.replaceState(null, "", "/auth/callback");
  if (authError) { sessionStorage.removeItem("lrnmath_delete_google_reauth");status.textContent = messages[0]; return; }
  if (!code || !cfg.authConfigured || !window.supabase) {
    status.textContent = messages[1]; return;
  }
  try {
    const projectRef = new URL(cfg.supabaseUrl).hostname.split(".")[0];
    const storageKey = `sb-${projectRef}-auth-token`;
    const sessionOnly = Boolean(sessionStorage.getItem(`${storageKey}-code-verifier`));
    const storage = {
      getItem: async (key) => sessionStorage.getItem(key) || localStorage.getItem(key),
      setItem: async (key, value) => {
        const target = sessionOnly ? sessionStorage : localStorage;
        target.setItem(key, value);
      },
      removeItem: async (key) => { sessionStorage.removeItem(key); localStorage.removeItem(key); },
    };
    const client = window.supabase.createClient(cfg.supabaseUrl, cfg.supabasePublishableKey, {
      auth: { flowType: "pkce", detectSessionInUrl: false, persistSession: true, autoRefreshToken: true, storage },
    });
    const { data, error } = await client.auth.exchangeCodeForSession(code);
    if (error || !data?.session?.access_token) throw error || new Error("no_session");
    const deleting=sessionStorage.getItem("lrnmath_delete_google_reauth");
    if(deleting){
      sessionStorage.removeItem("lrnmath_delete_google_reauth");
      if(data.session.user?.id!==deleting){
        await client.auth.signOut();
        throw new Error("oauth_account_mismatch");
      }
      sessionStorage.setItem("lrnmath_delete_google_verified",deleting);
      location.replace("/dashboard?page=profile");
      return;
    }
    // The existing login page checks /me and routes incomplete profiles to onboarding.
    location.replace("/login");
  } catch (error) {
    sessionStorage.removeItem("lrnmath_delete_google_reauth");
    console.error("[LrnMath OAuth] callback failed", { code: error?.code || "unknown" });
    status.textContent = messages[1];
  }
})();

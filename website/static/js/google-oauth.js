(() => {
  const button = document.querySelector("[data-google-oauth]");
  if (!button) return;
  const status = document.querySelector("[data-oauth-status]");
  const copy = {
    ru: ["Продолжить с Google", "Открываем Google…", "Не удалось начать вход через Google. Попробуйте ещё раз."],
    kk: ["Google арқылы жалғастыру", "Google ашылуда…", "Google арқылы кіру басталмады. Қайта көріңіз."],
    en: ["Continue with Google", "Opening Google…", "Could not start Google sign-in. Please try again."],
  };
  const messages = () => copy[window.LrnLanguage?.get() || localStorage.getItem("lrnmath_language")] || copy.ru;
  const updateLabel = () => { if (!button.disabled) button.querySelector("span").textContent = messages()[0]; };
  updateLabel();
  window.addEventListener("lrn-language-changed", updateLabel);
  let pending = false;
  button.addEventListener("click", async () => {
    if (pending) return;
    const client = window.lrnMathAuthClient;
    if (!client) { status.textContent = messages()[2]; return; }
    pending = true; button.disabled = true; status.textContent = messages()[1];
    try {
      const { error } = await client.auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: `${location.origin}/auth/callback`, scopes: "email profile" },
      });
      if (error) throw error;
    } catch (error) {
      console.error("[LrnMath OAuth] start failed", { code: error?.code || "unknown" });
      status.textContent = messages()[2]; pending = false; button.disabled = false;
    }
  });
})();

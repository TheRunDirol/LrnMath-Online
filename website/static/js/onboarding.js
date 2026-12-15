(() => {
  const $ = (selector) => document.querySelector(selector);
  const allowedPets = new Set(["Луми", "Луна", "Искра", "Пиксель"]);
  const allowedMath = new Set(["Начальный", "Средний", "Продвинутый"]);
  const status = (message) => { const node = $("#onboarding-status"); if (node) node.textContent = message || ""; };
  const section = $("#onboarding");
  if (!section) return;
  const stepNodes = [...section.querySelectorAll(".on-step")];
  let session = null, profile = null, settings = null, working = false;

  function setStep(step) {
    step = Math.max(1, Math.min(3, Number(step) || 1));
    stepNodes.forEach((node) => { node.hidden = Number(node.dataset.step) !== step; });
    const label = $("#onboarding-progress");
    if (label) label.textContent = `Шаг ${step} из 3`;
    if (step === 3) renderSummary();
  }
  function renderSummary() {
    const node = $("#onboarding-summary");
    if (node) node.textContent = `${$("#on-username").value} · ${$('input[name="on-pet"]:checked')?.value || "питомец не выбран"} · ${$("#on-math").value}`;
  }
  function busy(value) {
    working = value;
    section.querySelectorAll("button,input,select").forEach((el) => { el.disabled = value; });
  }
  async function api(path, options = {}) {
    if (!session?.access_token) throw new Error("Сессия не найдена. Войдите в аккаунт снова.");
    const response = await fetch(`/api/v1${path}`, { ...options, headers: { "Content-Type": "application/json", Authorization: `Bearer ${session.access_token}`, ...(options.headers || {}) } });
    const data = response.status === 204 ? {} : await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Ошибка сервера (${response.status})`);
    return data;
  }
  function fillForm() {
    $("#on-username").value = profile.username || "";
    $("#on-birth").value = profile.birth_date || "";
    window.LrnCountries?.ready.then(() => { window.LrnCountries.setValue("on-country",profile.country_code || ""); }).catch(() => status("Не удалось загрузить список стран. Повторите загрузку страницы."));
    $("#on-education").value = window.LrnEducation?.canonical(profile.education) || profile.education || "";
    $("#on-course").value = profile.study_course || "";
    window.LrnEducation?.refresh();
    $("#on-math").value = settings.math_level || "";
    const pet = allowedPets.has(settings.pet) ? settings.pet : "";
    const petRadio = [...document.querySelectorAll('input[name="on-pet"]')].find((el) => el.value === pet);
    if (petRadio) petRadio.checked = true;
  }
  function currentStep() {
    if (!(profile.username && profile.birth_date && profile.country_code && profile.education && settings.math_level)) return 1;
    if (!settings.pet_saved) return 2;
    return 3;
  }
  async function refresh(initialProfile = null) {
    busy(true); status("Загружаем сохранённые настройки…");
    try {
      const [p, s] = await Promise.all([initialProfile || api("/me"), api("/me/settings")]);
      profile = p; settings = s;
      if (p.onboarding_completed) { location.reload(); return; }
      fillForm();
      section.hidden = false;
      const account = $("#account"); if (account) account.hidden = false;
      const auth = $("#auth"); if (auth) auth.hidden = true;
      document.querySelectorAll("#account > section:not(#onboarding)").forEach((el) => { el.hidden = true; });
      setStep(currentStep()); status("");
    } catch (error) {
      section.hidden = false;
      status(error.message + " Проверьте соединение и нажмите «Повторить загрузку».");
      const retry = $("#onboarding-retry"); if (retry) retry.hidden = false;
    } finally { busy(false); }
  }
  async function run(action, next) {
    if (working) return;
    busy(true); status("Сохраняем…");
    try { await action(); await refresh(); if (next) setStep(next); }
    catch (error) { status(error.message); }
    finally { busy(false); }
  }
  $("#onboarding-profile")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const math = $("#on-math").value;
    if (!allowedMath.has(math)) { status("Выберите уровень математики."); return; }
    run(async () => {
      const body = { username: $("#on-username").value.trim(), birth_date: $("#on-birth").value || null, country_code: $("#on-country").value || null, education: $("#on-education").value.trim(), study_course: $("#on-course").value.trim() };
      await api("/me", { method: "PATCH", body: JSON.stringify(body) });
      await api("/me/settings", { method: "PATCH", body: JSON.stringify({ preferences: { math_level: math } }) });
    }, 2);
  });
  $("#on-pet-save")?.addEventListener("click", () => {
    const pet = $('input[name="on-pet"]:checked')?.value;
    if (!allowedPets.has(pet)) { status("Выберите питомца."); return; }
    run(() => api("/me/settings", { method: "PATCH", body: JSON.stringify({ pet, pet_name: pet }) }), 3);
  });
  $("#onboarding-confirm")?.addEventListener("click", () => run(async () => {
    const verified = await api("/me");
    const prefs = await api("/me/settings");
    if (!(verified.username && verified.birth_date && verified.country_code && verified.education && prefs.pet_saved && allowedMath.has(prefs.math_level))) throw new Error("Не все настройки сохранены. Вернитесь к незаполненному шагу.");
    await api("/me", { method: "PATCH", body: JSON.stringify({ onboarding_completed: true }) });
    location.reload();
  }));
  $("#onboarding-retry")?.addEventListener("click", refresh);
  window.addEventListener("lrn-profile-loaded", (event) => {
    session = event.detail?.session || null;
    if (!session) { section.hidden = true; return; }
    profile = event.detail?.profile || null;
    if (profile) refresh(profile);
  });
})();



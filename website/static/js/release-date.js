(() => {
  const nodes = [...document.querySelectorAll("[data-release-date]")];
  if (!nodes.length) return;
  let publishedAt = null;
  function render() {
    if (!publishedAt) return;
    const language = window.LrnLanguage?.get?.() || localStorage.getItem("lrnmath_language") || "ru";
    const locale = {ru: "ru-RU", kk: "kk-KZ", en: "en-GB"}[language] || "ru-RU";
    const label = {ru: "Последнее обновление", kk: "Соңғы жаңарту", en: "Last updated"}[language] || "Последнее обновление";
    const date = new Date(publishedAt);
    if (Number.isNaN(date.getTime())) return;
    const formatted = new Intl.DateTimeFormat(locale, {
      day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Almaty"
    }).format(date);
    for (const node of nodes) {
      node.textContent = `${label}: ${formatted}`;
      node.hidden = false;
    }
  }
  window.addEventListener("lrn-language-changed", render);
  fetch("/desktop-release", {signal: AbortSignal.timeout(6000)})
    .then(response => response.ok ? response.json() : null)
    .then(data => { publishedAt = data?.published_at || null; render(); })
    .catch(() => {});
})();

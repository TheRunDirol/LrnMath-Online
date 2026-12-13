(() => {
  const root = document.querySelector("#download");
  if (!root) return;
  const status = root.querySelector("#desktop-release-status");
  const details = root.querySelector("#desktop-release-details");
  const formatBytes = (value) => {
    const size = Number(value);
    if (!Number.isFinite(size) || size <= 0) return "Размер не указан";
    return `${(size / 1024 / 1024).toLocaleString("ru-RU", { maximumFractionDigits: 1 })} МБ`;
  };
  const formatDate = (value) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "Дата не указана" : new Intl.DateTimeFormat("ru-RU", {
      day: "numeric", month: "long", year: "numeric", timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    }).format(date);
  };
  const fail = (text) => { status.textContent = text; status.hidden = false; };
  fetch("/api/v1/desktop/release", { headers: { Accept: "application/json" }, signal: AbortSignal.timeout(6000) })
    .then(async (response) => {
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Object.assign(new Error(data.message || ""), { status: response.status });
      return data;
    })
    .then((release) => {
      if (!release.available) { fail(release.message || "Релиз приложения пока не опубликован."); return; }
      const assets = release.assets || {};
      for (const [kind, id] of [["installer", "desktop-installer"], ["portable", "desktop-portable"]]) {
        const asset = assets[kind];
        const link = root.querySelector(`#${id}`);
        const meta = root.querySelector(`#${id}-meta`);
        if (!asset || !/^https:\/\/github\.com\//.test(asset.url) || !/^[a-f\d]{64}$/i.test(asset.sha256 || "")) continue;
        link.href = asset.url;
        link.hidden = false;
        meta.textContent = `${formatBytes(asset.size)} · SHA-256: ${asset.sha256}`;
      }
      if (![...root.querySelectorAll(".desktop-download-link")].some((link) => !link.hidden)) {
        fail("Выпуск найден, но проверенные файлы для Windows пока недоступны."); return;
      }
      root.querySelector("#desktop-release-version").textContent = release.version || "Версия не указана";
      root.querySelector("#desktop-release-date").textContent = formatDate(release.published_at);
      details.hidden = false;
      status.hidden = true;
    })
    .catch((error) => {
      fail(window.LrnMathErrors?.message(error, "Не удалось загрузить сведения о выпуске. Попробуйте позже.")
        || "Не удалось загрузить сведения о выпуске. Попробуйте позже.");
    });
})();

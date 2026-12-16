/* Browser-local date formatting in the selected application language. */
(() => {
  const locale=()=>({ru:"ru-RU",kk:"kk-KZ",en:"en-GB"})[window.LrnLanguage?.get?.()||localStorage.getItem("lrnmath_language")]||"ru-RU";
  function parse(value) {
    if (value === null || value === undefined || value === "") return null;
    if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : { date: value, dateOnly: false };
    if (typeof value !== "string") return null;
    const raw = value.trim(); if (!raw) return null;
    const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw);
    if (day) { const d = new Date(Number(day[1]), Number(day[2]) - 1, Number(day[3])); return Number.isNaN(d.getTime()) ? null : { date: d, dateOnly: true }; }
    const normalized = raw.includes(" ") && !raw.includes("T") ? raw.replace(" ", "T") : raw;
    const d = new Date(normalized); return Number.isNaN(d.getTime()) ? null : { date: d, dateOnly: false };
  }
  function format(value, withTime, fallback = "—") {
    const parsed = parse(value); if (!parsed) return fallback;
    const d = parsed.date;
    const options={day:"numeric",month:"long",year:"numeric"};
    if(withTime&&!parsed.dateOnly)Object.assign(options,{hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
    return new Intl.DateTimeFormat(locale(),options).format(d);
  }
  function formatPeriod(value, fallback = "—") {
    const parsed = parse(value); if (!parsed) return fallback;
    return new Intl.DateTimeFormat(locale(),{day:"numeric",month:"long"}).format(parsed.date);
  }
  window.LrnDates = Object.freeze({ formatDate: (value, fallback) => format(value, false, fallback), formatDateTime: (value, fallback) => format(value, true, fallback), formatPeriod });
})();

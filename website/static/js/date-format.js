/* One browser-local Russian date formatter for all Website views. */
(() => {
  const months = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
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
    const parts = new Intl.DateTimeFormat("ru-RU", {day:"numeric", month:"long", year:"numeric"}).formatToParts(d);
    const part = type => parts.find(item => item.type === type)?.value || "";
    const label = `${part("day")} ${part("month")} ${part("year")} г.`;
    return withTime && !parsed.dateOnly ? `${label}, ${String(d.getHours()).padStart(2,"0")}:${String(d.getMinutes()).padStart(2,"0")}` : label;
  }
  function formatPeriod(value, fallback = "—") {
    const parsed = parse(value); if (!parsed) return fallback;
    const parts = new Intl.DateTimeFormat("ru-RU", {day:"numeric", month:"long"}).formatToParts(parsed.date);
    return `${parts.find(item=>item.type==="day")?.value||""} ${parts.find(item=>item.type==="month")?.value||""}`;
  }
  window.LrnDates = Object.freeze({ formatDate: (value, fallback) => format(value, false, fallback), formatDateTime: (value, fallback) => format(value, true, fallback), formatPeriod });
})();

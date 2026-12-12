"""Consistent Russian date labels for local UI; stored timestamps stay untouched."""

from datetime import date, datetime

_MONTHS = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)

def _parse_local(value):
    if value is None or value == "":
        return None, False
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime(value.year, value.month, value.day)
        return parsed, True
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None, False
        try:
            parsed_date = date.fromisoformat(raw)
            return datetime(parsed_date.year, parsed_date.month, parsed_date.day), True
        except ValueError:
            try:
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                for pattern, has_time in (("%d.%m.%Y %H:%M", True), ("%Y-%m-%d %H:%M %Z", True), ("%d.%m.%Y", False)):
                    try:
                        parsed = datetime.strptime(raw, pattern)
                        if not has_time:
                            return parsed, True
                        break
                    except ValueError:
                        continue
                else:
                    return None, False
    else:
        return None, False
    # Naive database values represent local wall time; aware values are converted once.
    try:
        return parsed.astimezone(), False
    except (OverflowError, OSError, ValueError):
        return None, False

def _label(parsed, with_time):
    return f"{parsed.day} {_MONTHS[parsed.month - 1]} {parsed.year} г." + (
        f", {parsed.hour:02d}:{parsed.minute:02d}" if with_time else ""
    )

def format_ru_date(value, fallback="—"):
    parsed, _ = _parse_local(value)
    return _label(parsed, False) if parsed else fallback

def format_ru_datetime(value, fallback="—"):
    parsed, is_date = _parse_local(value)
    return _label(parsed, not is_date) if parsed else fallback

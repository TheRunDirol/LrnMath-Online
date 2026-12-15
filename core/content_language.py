"""Manual content translations; source text and answer identifiers stay stable."""

LANGUAGES = ("ru", "kk", "en")


def language(value):
    return value if value in LANGUAGES else "ru"


def translated(source, translations, selected, fields):
    """Overlay only present fields. Partial translations fall back per field."""
    result = dict(source)
    variant = (translations or {}).get(language(selected))
    if not isinstance(variant, dict):
        result["translation_fallback"] = language(selected) != "ru"
        return result
    missing = False
    for field in fields:
        value = variant.get(field)
        if isinstance(value, str) and value.strip():
            result[field] = value
        elif isinstance(value, list) and value:
            result[field] = value
        elif isinstance(value, dict) and value:
            result[field] = value
        else:
            missing = True
    result["translation_fallback"] = missing and language(selected) != "ru"
    return result


def validate_translations(value, fields, *, max_items=50):
    """Validate bounded manual text without touching formulas or answer keys."""
    if not isinstance(value, dict) or set(value) - set(LANGUAGES):
        raise ValueError("Укажите переводы RU, KZ или ENG")
    result = {}
    for locale, variant in value.items():
        if not isinstance(variant, dict) or set(variant) - set(fields):
            raise ValueError("Перевод содержит неизвестное поле")
        clean = {}
        for field, limit in fields.items():
            if field not in variant:
                continue
            item = variant[field]
            if isinstance(item, str) and len(item) <= limit and "\x00" not in item:
                clean[field] = item.strip()
            elif field == "options" and isinstance(item, list) and len(item) <= max_items and all(
                isinstance(option, str) and len(option) <= limit and "\x00" not in option for option in item
            ):
                clean[field] = [option.strip() for option in item]
            else:
                raise ValueError("Проверьте длину и формат перевода")
        result[locale] = clean
    return result

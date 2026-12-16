"""Manual content translations; source text and answer identifiers stay stable."""
from dataclasses import replace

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


def question_versions(prompt, hint, explanation, options, variants):
    """Normalize display text by stable option ID. Answer keys never enter this map."""
    options = list(options or [])
    result = {"ru": {"prompt": prompt, "hint": hint or "", "explanation": explanation or "",
                     "options": {str(item["id"]): item["text"] for item in options}}}
    for code in ("kk", "en"):
        variant = (variants or {}).get(code)
        if not isinstance(variant, dict):
            continue
        labels = variant.get("options")
        option_text = {}
        if isinstance(labels, list):
            option_text = {str(item["id"]): text for item, text in zip(options, labels)
                           if isinstance(text, str) and text.strip()}
        elif isinstance(labels, dict):
            option_text = {str(item["id"]): labels[str(item["id"])] for item in options
                           if isinstance(labels.get(str(item["id"])), str) and labels[str(item["id"])].strip()}
        result[code] = {"prompt": variant.get("prompt") or variant.get("question_text") or "",
                        "hint": variant.get("hint") or "", "explanation": variant.get("explanation") or "",
                        "options": option_text}
    return result


def localize_question(question, selected):
    """Change display text while retaining question and answer IDs."""
    selected = language(selected)
    versions = question.translations or {}
    source_language = language(question.source_language)
    original = versions.get(source_language, {})
    variant = versions.get(selected, {})
    missing = selected != source_language and not variant.get("prompt")
    values = {}
    for field in ("prompt", "hint", "explanation"):
        base = original.get(field, getattr(question, field))
        values[field] = variant.get(field) or base
        if selected != source_language and base and not variant.get(field):
            missing = True
    options = []
    for item in question.options:
        key = str(item["id"])
        base = original.get("options", {}).get(key, item["text"])
        label = variant.get("options", {}).get(key)
        if selected != source_language and not label:
            missing = True
        options.append({**item, "text": label or base})
    return replace(question, **values, options=tuple(options), translations=versions,
                   source_prompt=original.get("prompt") or question.source_prompt or question.prompt,
                   translation_fallback=bool(missing))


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

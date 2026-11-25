"""Stable filesystem-safe identifiers derived from the existing Russian names."""

import re
import unicodedata


_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
}


def stable_id(name: str) -> str:
    """Create a deterministic ASCII slug without changing the source label."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Для ID требуется непустое название.")
    name = unicodedata.normalize("NFKC", name).casefold()
    parts = []
    for char in name:
        if char in _CYRILLIC:
            parts.append(_CYRILLIC[char])
        elif char.isascii() and char.isalnum():
            parts.append(char)
        else:
            parts.append("_")
    return re.sub(r"_+", "_", "".join(parts)).strip("_")


def lesson_id(subject_id: str, topic_id: str) -> str:
    return f"{subject_id}.{topic_id}"

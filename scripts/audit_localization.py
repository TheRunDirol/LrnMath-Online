"""Read-only inventory of static auth text and bundled lesson translations.

Run from the project root. Missing items are reported, never filled with generated text.
"""

import json
import argparse
import re
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUTH_PAGES = (
    "login.html", "register.html", "forgot-password.html", "reset-password.html",
    "confirm-email.html", "oauth-callback.html",
)
TEXT_FIELDS = {
    "title", "learning_objectives", "prerequisite_knowledge", "definition", "explanation",
    "beginner_guide", "summary", "practical_applications", "meaning", "description",
    "suggested_visual", "steps", "problem", "solution_steps", "text", "prompt",
    "hint", "question", "answer", "example", "plain_text",
}
STRUCTURED_TEXT_FIELDS = {
    "notations", "formulas", "variables", "derivations", "examples", "visual_interpretation",
    "common_mistakes", "practice_tasks", "self_check", "legacy_source",
}


def missing_translation(source, version, path=""):
    """Report every text leaf while ignoring IDs, math expressions and answer keys."""
    missing = []
    if isinstance(source, dict):
        for key, value in source.items():
            if key not in TEXT_FIELDS | STRUCTURED_TEXT_FIELDS:
                continue
            child = version.get(key) if isinstance(version, dict) else None
            missing.extend(missing_translation(value, child, f"{path}.{key}" if path else key))
    elif isinstance(source, list):
        if not source:
            return []
        valid_list = isinstance(version, list) and len(version) == len(source)
        if not valid_list:
            missing.append(path + " (item count)")
        for index, value in enumerate(source):
            child = version[index] if valid_list else None
            missing.extend(missing_translation(value, child, f"{path}[{index}]"))
    elif isinstance(source, str) and source.strip():
        # Numeric answers and unchanged mathematical notation need no translation.
        if re.search("[А-Яа-яЁё]", source) and (
            not isinstance(version, str) or not version.strip() or len(source) > 15 and version == source
        ):
            missing.append(path)
        elif isinstance(version, str) and version.strip():
            source_numbers = sorted(re.findall(r"\d+(?:[.,]\d+)?", source))
            translated_numbers = sorted(re.findall(r"\d+(?:[.,]\d+)?", version))
            if source_numbers != translated_numbers:
                missing.append(path + " (numbers changed)")
            source_commands = sorted(re.findall(r"\\[A-Za-z]+", source))
            translated_commands = sorted(re.findall(r"\\[A-Za-z]+", version))
            if source_commands != translated_commands:
                missing.append(path + " (LaTeX changed)")
    return missing


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = set()
        self.hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden_depth += 1
        for name, value in attrs:
            if name in {"placeholder", "aria-label", "title", "alt"} and value and re.search("[А-Яа-яЁё]", value):
                self.values.add(value.strip())

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden_depth = max(0, self.hidden_depth - 1)

    def handle_data(self, data):
        value = data.strip()
        if not self.hidden_depth and re.search("[А-Яа-яЁё]", value):
            self.values.add(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discipline", help="Audit only one data/lessons directory")
    parser.add_argument("--desktop", action="store_true", help="Also audit Desktop UI literals")
    parser.add_argument("--desktop-details", action="store_true", help="List Desktop literals and dynamic expressions")
    args = parser.parse_args()
    language_js = (ROOT / "website/static/js/language.js").read_text(encoding="utf-8")
    # Covers source strings in the public and authentication dictionaries.
    dictionary_keys = set(re.findall(r'"((?:[^"\\]|\\.)+)"\s*:\s*\[', language_js))
    missing_auth = {}
    for name in AUTH_PAGES:
        parser = VisibleText()
        parser.feed((ROOT / "website" / name).read_text(encoding="utf-8"))
        missing = sorted(value for value in parser.values if value not in dictionary_keys)
        if missing:
            missing_auth[name] = missing
    lesson_root = ROOT / "data/lessons"
    if args.discipline:
        lesson_root = lesson_root / args.discipline
        if not lesson_root.is_dir() or lesson_root.parent != ROOT / "data/lessons":
            parser.error("Unknown lesson discipline")
    lessons = sorted(lesson_root.rglob("*.json"))
    missing_lessons = {"kk": [], "en": []}
    for path in lessons:
        document = json.loads(path.read_text(encoding="utf-8"))
        for language in missing_lessons:
            variant = (document.get("translations") or {}).get(language) or {}
            missing = missing_translation(document, variant)
            if missing:
                missing_lessons[language].append((str(path.relative_to(ROOT)), missing))
    print(f"Authentication pages with untranslated static text: {len(missing_auth)}/{len(AUTH_PAGES)}")
    for name, values in missing_auth.items():
        print(f"  {name}: {len(values)} missing")
        for value in values:
            print(f"    {value}")
    print(f"Bundled lessons: {len(lessons)}")
    for language, files in missing_lessons.items():
        print(f"  {language}: {len(files)} lessons with missing text fields")
        for filename, fields in files[:10]:
            print(f"    {filename}: {len(fields)} missing, e.g. {', '.join(fields[:5])}")
    desktop_missing = False
    if args.desktop or args.desktop_details:
        from audit_desktop_localization import report
        desktop_missing = report(details=args.desktop_details)
    return 1 if missing_auth or any(missing_lessons.values()) or desktop_missing else 0


if __name__ == "__main__":
    raise SystemExit(main())

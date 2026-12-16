"""Apply manually authored lesson text without changing stable IDs or mathematics."""
from copy import deepcopy

TEXT_FIELDS = frozenset({
    "title", "learning_objectives", "prerequisite_knowledge", "definition", "explanation",
    "beginner_guide", "summary", "practical_applications", "meaning", "description",
    "suggested_visual", "steps", "problem", "solution_steps", "text", "prompt",
    "hint", "question", "answer", "example", "plain_text",
})
CONTAINERS = frozenset({
    "notations", "formulas", "variables", "derivations", "examples", "visual_interpretation",
    "common_mistakes", "practice_tasks", "self_check", "legacy_source",
})


def _overlay(source, version):
    if isinstance(source, dict):
        return {key: _overlay(value, version.get(key) if isinstance(version, dict) else None)
                if key in TEXT_FIELDS | CONTAINERS else deepcopy(value)
                for key, value in source.items()}
    if isinstance(source, list):
        if not isinstance(version, list) or len(version) != len(source):
            return deepcopy(source)
        return [_overlay(value, version[index]) for index, value in enumerate(source)]
    if isinstance(source, str) and isinstance(version, str) and version.strip():
        return version
    return source


def apply_lesson_translation(source, version):
    """Apply text-only changes from an aligned lesson version."""
    return _overlay(source, version) if isinstance(source, dict) and isinstance(version, dict) else source


def localized_lesson(source, selected):
    """Overlay supported text fields; formulas, answer keys and IDs stay original."""
    if not isinstance(source, dict) or selected not in {"kk", "en"}:
        return source
    variant = (source.get("translations") or {}).get(selected)
    return apply_lesson_translation(source, variant) if isinstance(variant, dict) else source

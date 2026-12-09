"""Persistent local UI preferences, stored in the existing settings table."""
from copy import deepcopy


DEFAULT_PREFERENCES = {
    "theme": "dark",
    "scale": 100,
    "text_size": 12,
    "transition_animations": False,
    "reward_animations": False,
    "ai_panel_open": True,
    "sound_enabled": True,
    "sound_volume": 65,
    "sound_effects": {
        "click": True, "correct": True, "incorrect": True, "test_complete": True,
        "xp": True, "level_up": True, "achievement": True,
    },
}


def normalize_preferences(value):
    result = deepcopy(DEFAULT_PREFERENCES)
    if isinstance(value, dict):
        result.update({key: val for key, val in value.items() if key in result})
        effects = value.get("sound_effects")
        if isinstance(effects, dict):
            result["sound_effects"].update({key: bool(val) for key, val in effects.items() if key in result["sound_effects"]})
    if result["theme"] not in {"dark", "light", "auto"}: result["theme"] = "dark"
    if result["scale"] not in {90, 100, 110, 125, 150}: result["scale"] = 100
    result["text_size"] = max(11, min(18, int(result["text_size"])))
    result["sound_volume"] = max(0, min(100, int(result["sound_volume"])))
    result["transition_animations"] = bool(result["transition_animations"])
    result["reward_animations"] = bool(result["reward_animations"])
    result["ai_panel_open"] = bool(result["ai_panel_open"])
    result["sound_enabled"] = bool(result["sound_enabled"])
    return result


def load_preferences(db):
    return normalize_preferences(db.get_json_setting("ui_preferences", {}))


def save_preferences(db, value):
    normalized = normalize_preferences(value)
    db.set_json_setting("ui_preferences", normalized)
    return normalized


def resolve_theme(mode, *, system_dark):
    if mode == "auto": return "dark" if system_dark else "light"
    return mode if mode in {"dark", "light"} else "dark"

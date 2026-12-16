"""Persistent local UI preferences, stored in the existing settings table."""
from copy import deepcopy


DEFAULT_PREFERENCES = {
    "theme": "dark",
    "language": "ru",
    "notifications_enabled": False,
    "minimize_to_tray": True,
    "background_notifications": True,
    "scale": 100,
    "text_size": 13,
    "transition_animations": False,
    "reward_animations": False,
    "ai_panel_open": True,
    "sound_enabled": True,
    "sound_volume": 65,
    "sound_effects": {
        "click": True, "correct": True, "incorrect": True, "test_complete": True,
        "xp": True, "level_up": True, "achievement": True, "notification": True,
    },
}


def normalize_shared_preferences(value):
    """Accept legacy Desktop values and store one theme name on both clients."""
    result = dict(value)
    if result.get("theme") == "auto":
        result["theme"] = "system"
    if "theme" in result and result["theme"] not in ("dark", "light", "system"):
        result.pop("theme")
    if "language" in result and result["language"] not in ("ru", "kk", "en"):
        result.pop("language")
    if "notifications_enabled" in result and not isinstance(result["notifications_enabled"], bool):
        result.pop("notifications_enabled")
    return result


def normalize_preferences(value):
    result = deepcopy(DEFAULT_PREFERENCES)
    if isinstance(value, dict):
        result.update({key: val for key, val in normalize_shared_preferences(value).items()
                       if key in result and key != "sound_effects"})
        effects = value.get("sound_effects")
        if isinstance(effects, dict):
            result["sound_effects"].update({key: bool(val) for key, val in effects.items() if key in result["sound_effects"]})
    if result["scale"] not in (90, 100, 110, 125, 150):
        result["scale"] = 100
    for key, lower, upper in (("text_size", 11, 18), ("sound_volume", 0, 100)):
        try:
            number = int(result[key])
        except (TypeError, ValueError, OverflowError):
            number = DEFAULT_PREFERENCES[key]
        result[key] = max(lower, min(upper, number))
    result["transition_animations"] = bool(result["transition_animations"])
    result["reward_animations"] = bool(result["reward_animations"])
    result["ai_panel_open"] = bool(result["ai_panel_open"])
    result["sound_enabled"] = bool(result["sound_enabled"])
    result["minimize_to_tray"] = bool(result["minimize_to_tray"])
    result["background_notifications"] = bool(result["background_notifications"])
    return result


def load_preferences(db):
    return normalize_preferences(db.get_json_setting("ui_preferences", {}))


def save_preferences(db, value):
    normalized = normalize_preferences(value)
    db.set_json_setting("ui_preferences", normalized)
    return normalized


def resolve_theme(mode, *, system_dark):
    if mode in ("auto", "system"): return "dark" if system_dark else "light"
    return mode if mode in {"dark", "light"} else "dark"

"""Shared, deterministic XP and level progression rules."""

XP_PER_LEVEL = 100


def level_progress(xp: int) -> dict[str, int]:
    xp = max(0, int(xp))
    level = xp // XP_PER_LEVEL + 1
    into_level = xp % XP_PER_LEVEL
    return {
        "level": level,
        "xp_in_level": into_level,
        "xp_to_next": XP_PER_LEVEL - into_level,
        "level_xp": XP_PER_LEVEL,
        "progress_percent": into_level,
    }

"""Select an opt-in local Desktop profile for an isolated environment."""
import os
import re


def local_profile_name():
    name = os.getenv("LRNMATH_LOCAL_PROFILE", "").strip().lower()
    if name and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", name):
        raise ValueError("LRNMATH_LOCAL_PROFILE должен содержать до 32 латинских букв, цифр, дефисов или подчёркиваний")
    return name

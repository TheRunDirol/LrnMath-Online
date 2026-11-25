"""Shared helpers to resolve the active provider's API configuration."""

import os

from core.ai_gateway import PROVIDERS, get_active_provider, get_provider_api_key, get_provider_model


def active_provider_label():
    return PROVIDERS[get_active_provider()]["label"]


def active_ai_configured():
    return bool(get_provider_api_key())


def active_model():
    return get_provider_model()


def active_api_key_name():
    return PROVIDERS[get_active_provider()]["key_env"]


def active_provider():
    return get_active_provider()


def active_base_url():
    config = PROVIDERS[get_active_provider()]
    if config["base_env"]:
        return os.getenv(config["base_env"], config["default_url"]).strip()
    return ""

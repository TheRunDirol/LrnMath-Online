"""Keep UI tests away from the user's OS credential store."""
import pytest


@pytest.fixture(autouse=True)
def isolated_ui_credentials(request, monkeypatch):
    if getattr(request.cls, "__name__", None) not in {"UiStabilityTests", "LessonArchitectureTests"}:
        return
    from core.online_client import keyring
    credentials = {}
    monkeypatch.setattr(keyring, "get_password", lambda service, user: credentials.get((service, user)))
    monkeypatch.setattr(keyring, "set_password", lambda service, user, value: credentials.__setitem__((service, user), value))
    monkeypatch.setattr(keyring, "delete_password", lambda service, user: credentials.pop((service, user), None))

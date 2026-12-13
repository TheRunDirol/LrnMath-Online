"""Public release metadata endpoint tests; no external network is used."""
import json

import pytest


@pytest.fixture
def release_app(monkeypatch):
    from server.app import create_app

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "RATELIMIT_ENABLED": False,
    })
    return app


def test_release_endpoint_reports_unpublished_without_fabricating_links(release_app, monkeypatch):
    monkeypatch.delenv("LRNMATH_GITHUB_RELEASE_REPOSITORY", raising=False)
    response = release_app.test_client().get("/api/v1/desktop/release")
    assert response.status_code == 200
    assert response.json == {"available": False, "message": "Релиз приложения пока не опубликован."}


def test_release_endpoint_exposes_only_expected_real_assets_with_sha256(release_app, monkeypatch):
    import urllib.request

    monkeypatch.setenv("LRNMATH_GITHUB_RELEASE_REPOSITORY", "owner/project")
    payload = {
        "tag_name": "v1.2.3",
        "published_at": "2026-12-13T10:00:00Z",
        "assets": [
            {"name": "LrnMath-Setup.exe", "browser_download_url": "https://github.com/owner/project/releases/download/v1.2.3/LrnMath-Setup.exe", "size": 1200, "digest": "sha256:" + "a" * 64},
            {"name": "LrnMath-Portable.zip", "browser_download_url": "https://github.com/owner/project/releases/download/v1.2.3/LrnMath-Portable.zip", "size": 900, "digest": "sha256:" + "b" * 64},
            {"name": "unexpected.exe", "browser_download_url": "https://example.invalid/file.exe", "size": 200, "digest": "sha256:" + "c" * 64},
        ],
    }

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _limit):
            return json.dumps(payload).encode()

    monkeypatch.setattr(urllib.request, "urlopen", lambda _request, timeout: Response())
    response = release_app.test_client().get("/api/v1/desktop/release")
    assert response.status_code == 200
    assert response.json["available"] is True
    assert response.json["version"] == "v1.2.3"
    assert set(response.json["assets"]) == {"installer", "portable"}
    assert response.json["assets"]["installer"]["sha256"] == "a" * 64


def test_release_endpoint_rejects_assets_without_digest_and_handles_github_failure(release_app, monkeypatch):
    import urllib.request

    monkeypatch.setenv("LRNMATH_GITHUB_RELEASE_REPOSITORY", "owner/project")

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _limit):
            return json.dumps({"tag_name": "v1.0.0", "assets": [{
                "name": "LrnMath-Setup.exe", "browser_download_url": "https://github.com/owner/project/setup.exe",
                "size": 10,
            }]}).encode()

    monkeypatch.setattr(urllib.request, "urlopen", lambda _request, timeout: Response())
    response = release_app.test_client().get("/api/v1/desktop/release")
    assert response.status_code == 200
    assert response.json["available"] is False
    assert "assets" not in response.json

    monkeypatch.setattr(urllib.request, "urlopen", lambda *_args, **_kwargs: (_ for _ in ()).throw(TimeoutError()))
    release_app.extensions.pop("lrnmath_desktop_release_cache", None)
    failed = release_app.test_client().get("/api/v1/desktop/release")
    assert failed.status_code == 503
    assert failed.json == {"available": False, "message": "Не удалось загрузить сведения о выпуске. Попробуйте позже."}

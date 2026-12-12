from dotenv import dotenv_values

from core import runtime_environment
from scripts.desktop_env import prepare_desktop_env


def test_frozen_runtime_reads_meipass_env_without_overriding_process_values(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / ".env").write_text(
        'SUPABASE_URL="https://bundle.example.test"\n'
        'SUPABASE_PUBLISHABLE_KEY="sb_publishable_test"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(runtime_environment.sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.delenv("LRNMATH_ENV_FILE", raising=False)
    monkeypatch.setenv("SUPABASE_URL", "https://process.example.test")
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)

    runtime_environment.load_runtime_environment()

    assert runtime_environment.sys._MEIPASS == str(bundle)
    assert __import__("os").environ["SUPABASE_URL"] == "https://process.example.test"
    assert __import__("os").environ["SUPABASE_PUBLISHABLE_KEY"] == "sb_publishable_test"


def test_explicit_env_file_does_not_override_existing_environment(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "local.env").write_text('SUPABASE_URL="https://file.example.test"\n', encoding="utf-8")
    monkeypatch.setattr(runtime_environment.sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("LRNMATH_ENV_FILE", "local.env")
    monkeypatch.setenv("SUPABASE_URL", "https://process.example.test")

    runtime_environment.load_runtime_environment()

    assert __import__("os").environ["SUPABASE_URL"] == "https://process.example.test"


def test_build_env_includes_desktop_settings_but_excludes_server_credentials(tmp_path):
    source = tmp_path / "source.env"
    destination = tmp_path / "stage" / ".env"
    source.write_text(
        'SUPABASE_URL="https://supabase.example.test"\n'
        'SUPABASE_PUBLISHABLE_KEY="sb_publishable_test"\n'
        'DEEPSEEK_API_KEY="synthetic-ai-key"\n'
        'LRNMATH_API_URL="https://api.example.test/api/v1"\n'
        'SUPABASE_SECRET_KEY="server-secret-test"\n'
        'DATABASE_URL="postgresql://server-only"\n'
        'RESEND_API_KEY="mail-secret-test"\n'
        'SUPABASE_JWT_ISSUER="https://server.example.test/auth/v1"\n',
        encoding="utf-8",
    )

    prepare_desktop_env(source, destination)
    packaged = dotenv_values(destination)

    assert packaged["SUPABASE_URL"] == "https://supabase.example.test"
    assert packaged["SUPABASE_PUBLISHABLE_KEY"] == "sb_publishable_test"
    assert packaged["DEEPSEEK_API_KEY"] == "synthetic-ai-key"
    assert packaged["LRNMATH_API_URL"] == "https://api.example.test/api/v1"
    assert "SUPABASE_SECRET_KEY" not in packaged
    assert "DATABASE_URL" not in packaged
    assert "RESEND_API_KEY" not in packaged
    assert "SUPABASE_JWT_ISSUER" not in packaged

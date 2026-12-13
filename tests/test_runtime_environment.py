from dotenv import dotenv_values

from core import runtime_environment
from scripts.desktop_env import desktop_data_files, prepare_desktop_env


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


def test_build_env_excludes_ai_and_server_credentials(tmp_path):
    source = tmp_path / "source.env"
    destination = tmp_path / "stage" / ".env"
    source.write_text(
        'SUPABASE_URL="https://supabase.example.test"\n'
        'SUPABASE_PUBLISHABLE_KEY="sb_publishable_test"\n'
        'DEEPSEEK_API_KEY="synthetic-ai-key"\n'
        'OPENAI_API_KEY="synthetic-openai-key"\n'
        'GEMINI_API_KEY="synthetic-gemini-key"\n'
        'CUSTOM_AI_API_KEY="synthetic-custom-key"\n'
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
    assert packaged["LRNMATH_API_URL"] == "https://api.example.test/api/v1"
    for name in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "CUSTOM_AI_API_KEY",
                 "SUPABASE_SECRET_KEY", "DATABASE_URL", "RESEND_API_KEY", "SUPABASE_JWT_ISSUER"):
        assert name not in packaged
    assert "synthetic-ai-key" not in destination.read_text(encoding="utf-8")
    for marker in ("synthetic-openai-key", "synthetic-gemini-key", "synthetic-custom-key"):
        assert marker not in destination.read_text(encoding="utf-8")


def test_runtime_environment_supplies_ai_key_without_embedding_it(tmp_path, monkeypatch):
    import os

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    source = tmp_path / "source.env"
    source.write_text(
        'SUPABASE_URL="https://supabase.example.test"\n'
        'SUPABASE_PUBLISHABLE_KEY="sb_publishable_test"\n'
        'DEEPSEEK_API_KEY="build-time-canary"\n',
        encoding="utf-8",
    )
    prepare_desktop_env(source, bundle / ".env")
    monkeypatch.setattr(runtime_environment.sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.delenv("LRNMATH_ENV_FILE", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "runtime-only-canary")

    runtime_environment.load_runtime_environment()

    assert os.environ["DEEPSEEK_API_KEY"] == "runtime-only-canary"
    assert "build-time-canary" not in (bundle / ".env").read_text(encoding="utf-8")


def test_embedded_credentials_in_endpoint_are_rejected_without_echo(tmp_path):
    import pytest

    source = tmp_path / "source.env"
    destination = tmp_path / "stage" / ".env"
    source.write_text(
        'SUPABASE_URL="https://supabase.example.test"\n'
        'SUPABASE_PUBLISHABLE_KEY="sb_publishable_test"\n'
        'LRNMATH_API_URL="https://user:canary-password@example.test/api?token=canary-token"\n',
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError) as raised:
        prepare_desktop_env(source, destination)
    assert "LRNMATH_API_URL" in str(raised.value)
    assert "canary-password" not in str(raised.value)
    assert "canary-token" not in str(raised.value)
    assert not destination.exists()


def test_pyinstaller_data_tree_omits_local_diagnostics(tmp_path):
    data_root = tmp_path / "data"
    (data_root / "lessons").mkdir(parents=True)
    (data_root / "subjects.json").write_text("{}", encoding="utf-8")
    (data_root / "lessons" / "lesson.json").write_text("{}", encoding="utf-8")
    (data_root / "ai_diagnostics.jsonl").write_text("local-only-canary", encoding="utf-8")

    packaged_paths = {destination for _, destination in desktop_data_files(data_root)}

    assert "data/subjects.json" in packaged_paths
    assert "data/lessons/lesson.json" in packaged_paths
    assert "data/ai_diagnostics.jsonl" not in packaged_paths

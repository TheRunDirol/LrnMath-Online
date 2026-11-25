"""Atomic, allow-listed .env updates for all configured AI providers."""

import os
from pathlib import Path


PROJECT_ROOT=Path(__file__).resolve().parents[1]
ENV_PATH=PROJECT_ROOT/".env"
CONFIG_KEYS={
    "AI_PROVIDER", "AI_TIMEOUT_MS",
    "GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_TIMEOUT_MS",
    "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL",
    "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL",
    "CUSTOM_AI_API_KEY", "CUSTOM_AI_MODEL", "CUSTOM_AI_BASE_URL",
}


def update_local_env(updates, remove=()):
    """Atomically change only the named Gemini variables; never return file contents."""
    unknown=(set(updates)|set(remove))-CONFIG_KEYS
    if unknown:raise ValueError("Недопустимый параметр локальной конфигурации.")
    lines=ENV_PATH.read_text(encoding="utf-8").splitlines(keepends=True) if ENV_PATH.exists() else []
    targets=set(updates)|set(remove); output=[]; written=set()
    for line in lines:
        stripped=line.lstrip()
        key=stripped.removeprefix("export ").split("=",1)[0].strip() if "=" in stripped else None
        if key not in targets:
            output.append(line); continue
        if key in remove or key in written:continue
        value=str(updates[key])
        safe='"'+value.replace("\\","\\\\").replace('"','\\"').replace("\n","\\n").replace("\r","\\r")+'"'
        output.append(f"{key}={safe}\n"); written.add(key)
    for key,value in updates.items():
        if key not in written:
            safe='"'+str(value).replace("\\","\\\\").replace('"','\\"').replace("\n","\\n").replace("\r","\\r")+'"'
            output.append(f"{key}={safe}\n")
    temp=ENV_PATH.with_name(ENV_PATH.name+".tmp")
    temp.write_text("".join(output),encoding="utf-8")
    temp.replace(ENV_PATH)
    for key in remove:os.environ.pop(key,None)
    for key,value in updates.items():os.environ[key]=str(value)
    return ENV_PATH.exists()

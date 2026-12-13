# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_all


ROOT = Path(SPECPATH).resolve()
sys.path.insert(0, str(ROOT))
from scripts.desktop_env import desktop_data_files, prepare_desktop_env

# Generate a build-only .env containing non-secret Desktop settings. Provider
# credentials must be supplied at runtime through the user's environment.
desktop_env = prepare_desktop_env(
    ROOT / ".env",
    ROOT / "build-onefile-test" / "embedded-env" / ".env",
)

datas = [
    *desktop_data_files(ROOT / "data"),
    ("assets/lrnmath.svg", "assets"),
    ("assets/fonts/inter", "assets/fonts/inter"),
    # Pet artwork is shared with the Website and loaded by ui.pet_assets.
    ("website/static/images", "website/static/images"),
    (str(desktop_env), "."),
]
binaries = []
hiddenimports = []
tmp_ret = collect_all("matplotlib")
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all("google.genai")
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ["main.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="LrnMath",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(ROOT / "assets" / "lrnmath.ico"),
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

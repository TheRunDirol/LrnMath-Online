# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all
import base64
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from dotenv import dotenv_values

# Only the public Supabase project settings may enter a Desktop bundle.
# Read the source file without loading AI or server secrets into the build process.
public_settings = dotenv_values(Path(SPECPATH) / ".env")
public_url = str(os.getenv("SUPABASE_URL") or public_settings.get("SUPABASE_URL") or "").strip().rstrip("/")
public_key = str(os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY")
                 or public_settings.get("SUPABASE_PUBLISHABLE_KEY")
                 or public_settings.get("SUPABASE_ANON_KEY") or "").strip()
public_key_ok = public_key.startswith("sb_publishable_")
if not public_key_ok and public_key:
    try:
        payload = public_key.split(".")[1]
        public_key_ok = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("role") == "anon"
    except (IndexError, ValueError, TypeError):
        public_key_ok = False
public_host = urlsplit(public_url)
public_config_files = []
if public_host.scheme == "https" and public_host.hostname and not public_host.username and not public_host.password and public_key_ok:
    public_config_path = Path(tempfile.mkdtemp(prefix="lrnmath-public-")) / "desktop-public-config.json"
    public_config_path.write_text(json.dumps({"supabaseUrl": public_url, "supabasePublishableKey": public_key}), encoding="utf-8")
    public_config_files.append((str(public_config_path), "."))

datas = [('data/lessons', 'data/lessons'), ('data/questions', 'data/questions'),
         ('data/exam_grading.json', 'data'), ('data/subjects.json', 'data'),
         ('assets/lrnmath.svg', 'assets'), ('assets/lrnmath.ico', 'assets'),
         ('assets/fonts/inter', 'assets/fonts/inter'),
         ('website/static/images/lumi.svg', 'website/static/images'),
         ('website/static/images/luna.svg', 'website/static/images'),
         ('website/static/images/iskra.svg', 'website/static/images'),
         ('website/static/images/pixel-mascot.svg', 'website/static/images'),
         ('website/static/icons/google-g.svg', 'website/static/icons')]
datas += public_config_files
binaries = []
hiddenimports = ['keyring.backends.Windows', 'win32ctypes.pywin32.win32cred']
tmp_ret = collect_all('matplotlib')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('google.genai')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]

a = Analysis(
    ['main.py'],
    pathex=[],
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
    [],
    exclude_binaries=True,
    name='LrnMath',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='assets/lrnmath.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='LrnMath',
)

"""Per-user Windows startup entry for the current Desktop executable."""
import subprocess
import sys
from pathlib import Path

_RUN_KEY=r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE="LrnMath"


def _command():
    args=[sys.executable]
    if not getattr(sys,"frozen",False):
        args.append(str(Path(__file__).resolve().parents[1]/"main.py"))
    return subprocess.list2cmdline(args)


def is_enabled():
    if sys.platform!="win32":return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,_RUN_KEY) as key:
            return winreg.QueryValueEx(key,_VALUE)[0]==_command()
    except FileNotFoundError:return False


def set_enabled(enabled):
    if sys.platform!="win32":raise OSError("Автозапуск поддерживается только в Windows")
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,_RUN_KEY,0,winreg.KEY_SET_VALUE) as key:
        if enabled:winreg.SetValueEx(key,_VALUE,0,winreg.REG_SZ,_command())
        else:
            try:winreg.DeleteValue(key,_VALUE)
            except FileNotFoundError:pass

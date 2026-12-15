"""Register Markdown Reader with Windows as an app for .md files (current user, no admin)."""

from __future__ import annotations

import sys
from pathlib import Path

MARKDOWN_EXTENSIONS = (".md", ".markdown")
PROG_ID = "MarkdownReader.Document"
APP_EXE_KEY = "MarkdownReader.exe"
_BASE = r"Software\Classes"


def launch_command(script: Path) -> str:
    """Command Windows runs to open a file with this app (%1 = the file)."""
    if getattr(sys, "frozen", False):  # packaged with PyInstaller etc.
        return f'"{sys.executable}" "%1"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    if pythonw.exists():
        exe = pythonw  # no console window
    return f'"{exe}" "{script.resolve()}" "%1"'


def _notify_shell() -> None:
    import ctypes

    SHCNE_ASSOCCHANGED = 0x08000000
    ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, 0, None, None)


def register_association(script: Path) -> None:
    import winreg

    hkcu = winreg.HKEY_CURRENT_USER
    command = launch_command(script)
    with winreg.CreateKey(hkcu, rf"{_BASE}\{PROG_ID}") as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "Markdown Document")
    with winreg.CreateKey(hkcu, rf"{_BASE}\{PROG_ID}\shell\open\command") as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)

    app_key = rf"{_BASE}\Applications\{APP_EXE_KEY}"
    with winreg.CreateKey(hkcu, app_key) as key:
        winreg.SetValueEx(key, "FriendlyAppName", 0, winreg.REG_SZ, "Markdown Reader")
    with winreg.CreateKey(hkcu, rf"{app_key}\shell\open\command") as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)
    with winreg.CreateKey(hkcu, rf"{app_key}\SupportedTypes") as key:
        for ext in MARKDOWN_EXTENSIONS:
            winreg.SetValueEx(key, ext, 0, winreg.REG_SZ, "")

    for ext in MARKDOWN_EXTENSIONS:
        with winreg.CreateKey(hkcu, rf"{_BASE}\{ext}") as key:
            try:
                winreg.QueryValueEx(key, "")
            except FileNotFoundError:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, PROG_ID)
        with winreg.CreateKey(hkcu, rf"{_BASE}\{ext}\OpenWithProgids") as key:
            winreg.SetValueEx(key, PROG_ID, 0, winreg.REG_NONE, b"")

    _notify_shell()


def unregister_association() -> None:
    import winreg

    hkcu = winreg.HKEY_CURRENT_USER

    def delete_tree(path: str) -> None:
        try:
            with winreg.OpenKey(hkcu, path, 0, winreg.KEY_ALL_ACCESS) as key:
                while True:
                    try:
                        child = winreg.EnumKey(key, 0)
                    except OSError:
                        break
                    delete_tree(rf"{path}\{child}")
            winreg.DeleteKey(hkcu, path)
        except FileNotFoundError:
            pass

    delete_tree(rf"{_BASE}\{PROG_ID}")
    delete_tree(rf"{_BASE}\Applications\{APP_EXE_KEY}")
    for ext in MARKDOWN_EXTENSIONS:
        try:
            with winreg.OpenKey(hkcu, rf"{_BASE}\{ext}\OpenWithProgids", 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, PROG_ID)
        except FileNotFoundError:
            pass
        try:
            with winreg.OpenKey(hkcu, rf"{_BASE}\{ext}", 0, winreg.KEY_ALL_ACCESS) as key:
                if winreg.QueryValueEx(key, "")[0] == PROG_ID:
                    winreg.DeleteValue(key, "")
        except FileNotFoundError:
            pass

    _notify_shell()

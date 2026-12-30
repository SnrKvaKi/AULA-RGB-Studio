import ctypes
import subprocess
import sys
import time
from pathlib import Path

import psutil


def running():
    return sorted(
        {
            p.info["name"]
            for p in psutil.process_iter(["name"])
            if p.info["name"] and p.info["name"].lower().endswith(".exe")
        },
        key=str.casefold,
    )


def active():
    if sys.platform != "win32":
        return ""
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = ctypes.c_void_p
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = ctypes.c_ulong()
    user.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).exe() if pid.value else ""
    except psutil.Error:
        return ""


class Switch:
    def __init__(self):
        self.last = self.pending = None
        self.since = 0

    def poll(self, exe, rules, default, delay, now=None):
        now = time.monotonic() if now is None else now
        path = exe.casefold().replace("\\", "/")
        if not path:
            self.pending = None
            return
        matches = [
            (priority, name)
            for program, name, priority in rules
            if program.casefold().replace("\\", "/") in (path, path.split("/")[-1])
        ]
        candidate = max(matches, key=lambda r: r[0])[1] if matches else default
        if self.pending != candidate:
            self.pending = candidate
            self.since = now
        if now - self.since >= delay and self.last != candidate:
            self.last = candidate
            return candidate


def autostart(enabled):
    import winreg

    args = (
        [sys.executable]
        if getattr(sys, "frozen", False)
        else [sys.executable, str(Path(sys.argv[0]).resolve())]
    )
    with winreg.CreateKey(
        winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
    ) as key:
        if enabled:
            winreg.SetValueEx(
                key,
                "AULA RGB Studio",
                0,
                winreg.REG_SZ,
                subprocess.list2cmdline(args + ["--tray"]),
            )
        else:
            try:
                winreg.DeleteValue(key, "AULA RGB Studio")
            except FileNotFoundError:
                pass

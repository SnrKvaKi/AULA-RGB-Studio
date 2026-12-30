"""Versioned JSON documents. Keep device identifiers in the file, never raw offsets."""

import json
import os
import re
import tempfile
from pathlib import Path
from time import time_ns

from core.layout import BLACK, NAMES, gradient

ROOT = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "AULA RGB Studio"
DEFAULT_PALETTE = ["#65efad", "#62d5f7", "#8075ff", "#ef7ac2", "#ffa76d", "#fef1be"]


def rgb(value):
    return tuple(bytes.fromhex(value.lstrip("#")))


def builtins():
    palettes = dict(
        Lagoon="bafa7b 4fffc3 29c0ef 5285ff",
        Sunset="77dcff 9988ff eb80b6 ffb46f",
        Violet="c486ff 714aff",
        Amber="ffce60 ff7939",
        Arctic="d5faff 64caff",
        Emerald="18ce86 00553e",
        Spider="ff2533 182bfc",
        Goblin="a8ff2b 42116a",
        Monochrome="ffffff ffffff",
    )
    result = {name: gradient([rgb(c) for c in colors.split()]) for name, colors in palettes.items()}
    result["Off"] = BLACK
    for name, color in [
        ("Minecraft", (63, 250, 101)),
        ("Counter-Strike", (255, 148, 34)),
    ]:
        result[name] = tuple(
            color if k in "W A S D SPACE LSHIFT LCTRL E R Q".split() else (0, 0, 0) for k in NAMES
        )
    result["Discord"] = ((100, 73, 230),) * 80
    return result


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read(path, limit=131072):
    with open(path, "rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("JSON too large")
    return json.loads(raw.decode("utf-8-sig"))


def valid_name(s):
    return isinstance(s, str) and 0 < len(s) <= 64 and s == s.strip() and s.isprintable()


def document(name, colors):
    return dict(version=1, name=name, keys=dict(zip(NAMES, colors, strict=True)))


def parse(data):
    if not isinstance(data, dict) or data.get("version") != 1 or not valid_name(data.get("name")):
        raise ValueError("Invalid preset")
    keys = data.get("keys")
    if not isinstance(keys, dict) or keys.keys() != set(NAMES):
        raise ValueError("Expected 80 F75 keys")
    for color in keys.values():
        if (
            not isinstance(color, list)
            or len(color) != 3
            or any(type(c) is not int or not 0 <= c <= 255 for c in color)
        ):
            raise ValueError("Invalid RGB")
    return data["name"], tuple(tuple(keys[k]) for k in NAMES)


def validate_settings(cfg):
    """Reject invalid local state before binding it to Qt or enabling automation."""
    if not isinstance(cfg, dict):
        raise ValueError("settings")

    def color(s):
        return isinstance(s, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", s)

    for k in ("flat", "live_usb", "demo", "auto", "startup", "to_tray"):
        if k in cfg and type(cfg[k]) is not bool:
            raise ValueError(k)
    for k in ("last", "default", "lang"):
        if k in cfg and not valid_name(cfg[k]):
            raise ValueError(k)
    for k in ("recent", "favorites"):
        values = cfg.get(k, [])
        if not isinstance(values, list) or not all(map(valid_name, values)):
            raise ValueError(k)
    if not color(cfg.get("accent", "#88dbb2")):
        raise ValueError("accent")
    delay = cfg.get("delay", 4)
    if type(delay) is not int or not 2 <= delay <= 120:
        raise ValueError("delay")
    palettes = cfg.get("palettes", {})
    if not isinstance(palettes, dict) or not all(map(valid_name, palettes)):
        raise ValueError("palettes")
    for values in [cfg.get("palette", DEFAULT_PALETTE), *palettes.values()]:
        if not isinstance(values, list) or not 4 <= len(values) <= 7 or not all(map(color, values)):
            raise ValueError("palette")
    rules = cfg.get("rules", [])
    if not isinstance(rules, list):
        raise ValueError("rules")
    for exe, preset, priority in rules:
        if (
            not isinstance(exe, str)
            or not exe.lower().endswith(".exe")
            or not valid_name(preset)
            or type(priority) is not int
            or not 0 <= priority <= 100
        ):
            raise ValueError("profile")


class Library:
    def __init__(self, path=ROOT / "studio.json"):
        self.path = path
        self.items = builtins()
        self.settings = {}
        self.warning = ""
        if path.exists():
            try:
                data = read(path, 16 * 1024**2)
                items = dict(parse(entry) for entry in data["presets"])
                settings = data["settings"]
                validate_settings(settings)
                if not items:
                    raise ValueError("Invalid settings")
                # Upgrade only untouched factory gaming maps from the first Studio release.
                for name in ("Minecraft", "Counter-Strike"):
                    corrected = self.items[name]
                    old = tuple((19, 26, 38) if c == (0, 0, 0) else c for c in corrected)
                    if items.get(name) == old:
                        items[name] = corrected
                self.items = items
                self.settings = settings
            except (KeyError, ValueError, TypeError, RecursionError, OSError) as exc:
                # Preserve the damaged original even if the user saves new presets.
                self.warning = str(exc)
                try:
                    path.rename(path.with_name(f"{path.stem}.invalid-{time_ns()}.json"))
                except OSError:
                    self.path = path.with_name(f"{path.stem}-recovered.json")

    def save(self):
        write(
            self.path,
            dict(
                settings=self.settings,
                presets=[document(k, v) for k, v in self.items.items()],
            ),
        )

"""Versioned JSON documents. Keep device identifiers in the file, never raw offsets."""

import json
import os
import tempfile
from pathlib import Path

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
            color if k in "W A S D SPACE LSHIFT LCTRL E R Q".split() else (19, 26, 38)
            for k in NAMES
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
                if not items or not isinstance(settings, dict):
                    raise ValueError("Invalid settings")
                self.items = items
                self.settings = settings
            except (KeyError, ValueError, TypeError, RecursionError, OSError) as exc:
                # Preserve the damaged original even if the user saves new presets.
                self.warning = str(exc)
                self.path = path.with_name("studio-recovered.json")

    def save(self):
        write(
            self.path,
            dict(
                settings=self.settings,
                presets=[document(k, v) for k, v in self.items.items()],
            ),
        )

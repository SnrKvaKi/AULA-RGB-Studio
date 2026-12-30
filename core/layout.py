"""ANSI F75. Coordinates in key pitches, independent of display DPI."""

from dataclasses import dataclass

import numpy as np
import open_aula_f75_api as aula

ROWS = (
    "ESC F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12",
    "GRAVE 1 2 3 4 5 6 7 8 9 0 MINUS EQUAL BACKSPACE DEL",
    "TAB Q W E R T Y U I O P LBRACKET RBRACKET BACKSLASH PGUP",
    "CAPS A S D F G H J K L SEMICOLON QUOTE ENTER PGDN",
    "LSHIFT Z X C V B N M COMMA PERIOD SLASH RSHIFT UP END",
    "LCTRL LWIN LALT SPACE FN RCTRL LEFT DOWN RIGHT",
)
LABELS = dict(
    zip(
        "GRAVE MINUS EQUAL LBRACKET RBRACKET BACKSLASH SEMICOLON QUOTE COMMA PERIOD SLASH UP LEFT DOWN RIGHT LSHIFT RSHIFT LCTRL RCTRL LWIN LALT SPACE".split(),
        "` - = [ ] \\ ; ' , . / ↑ ← ↓ → Shift Shift Ctrl Ctrl Win Alt —".split(),
        strict=True,
    )
)
WIDTHS = dict(
    BACKSPACE=2,
    TAB=1.5,
    BACKSLASH=1.5,
    CAPS=1.75,
    ENTER=2.25,
    LSHIFT=2.25,
    RSHIFT=1.75,
    LCTRL=1.25,
    LWIN=1.25,
    LALT=1.25,
    SPACE=6.25,
    FN=1.25,
    RCTRL=1.25,
)
WIDTH, HEIGHT = 16.3, 6.61


@dataclass(frozen=True)
class Key:
    name: str
    x: float
    y: float
    width: float

    @property
    def label(self):
        return LABELS.get(self.name, self.name.title() if len(self.name) > 2 else self.name)

    @property
    def center(self):
        return self.x + self.width / 2, self.y + 0.5


def layout():
    for row, names in enumerate(ROWS):
        x = 0
        for name in names.split():
            if name in ("F1", "F5", "F9"):
                x += 0.68
            if name in ("DEL", "PGUP", "PGDN", "END"):
                x = 15.3
            if name == "UP":
                x = 14.16
            if name == "LEFT":
                x = 13.16
            y = (
                row
                + (0.34 if row else 0)
                + (0.27 if name in ("LEFT", "RIGHT", "DOWN", "UP") else 0)
            )
            w = WIDTHS.get(name, 1)
            yield Key(name, x, y, w)
            x += w


KEYS = tuple(layout())
NAMES = tuple(k.name for k in KEYS)
if NAMES != tuple(aula.KEYS):
    raise RuntimeError("Unexpected F75 layout")
XY = np.array([k.center for k in KEYS]) / [WIDTH, HEIGHT]
X, Y = XY.T
BLACK = ((0, 0, 0),) * len(KEYS)


def frame(colors):
    return tuple(map(tuple, np.clip(np.rint(colors), 0, 255).astype(int).tolist()))


def scale(colors, brightness):
    return colors if brightness == 100 else frame(np.array(colors) * brightness / 100)


def palette_at(stops, t):
    return np.stack(
        [np.interp(t, np.linspace(0, 1, len(stops)), channel) for channel in zip(*stops)],
        axis=-1,
    )


def gradient(stops, axis=0, selection=None):
    points = XY[list(selection)] if selection else XY
    coord = points[:, axis] if axis < 2 else np.linalg.norm(points - points.mean(axis=0), axis=1)
    return frame(palette_at(stops, (coord - coord.min()) / max(np.ptp(coord), 1e-8)))

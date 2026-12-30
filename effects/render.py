import numpy as np

from core.layout import X, Y, frame, palette_at

R = np.hypot(X - 0.5, Y - 0.5)
TAU = 2 * np.pi
RAINBOW = [
    (255, 32, 55),
    (255, 179, 22),
    (155, 255, 60),
    (19, 255, 185),
    (31, 119, 255),
    (159, 70, 255),
    (255, 32, 55),
]
FIRE = [(40, 2, 0), (190, 27, 3), (255, 127, 9), (255, 245, 137)]


def wave(x):
    return 0.5 + 0.5 * np.sin(TAU * x)


def animate(mode, t, stops, speed=1, brightness=1, reverse=False, intensity=1, scale=1):
    t *= speed * (-1 if reverse else 1)
    x, y, r = X * scale, Y * scale, R * scale
    p = np.zeros_like(X)
    power = np.ones_like(X)
    if mode == 1:
        power = power * 0.08 + 0.92 * wave(0.35 * t)
    elif mode == 2:
        stops = RAINBOW
        p = (x - t * 0.24) % 1
    elif mode == 3:
        p = wave(0.16 * t) + p
    elif mode in (4, 5, 6):
        p = wave((x, y, r)[mode - 4] - 0.42 * t)
    elif mode == 7:
        stops = FIRE
        p = np.clip(
            0.8 * Y + 0.22 * wave(7 * x + y + t) + 0.17 * wave(14 * x + 2 * t) - 0.15,
            0,
            1,
        )
        power = 0.2 + 0.8 * p
    elif mode == 8:
        p = (t * 0.86 - y + wave(np.floor(x * 16) * 15.9) * 4) % 1
        power = np.exp(-p * 6)
    elif mode == 9:
        p = wave(x * 0.9 + 0.2 * t + 0.45 * wave(y * 0.57 - t * 0.23))
        power = 0.18 + 0.82 * wave(0.4 * x + 0.8 * y + 0.23 * t)
    elif mode == 10:
        rng = np.random.default_rng(75)
        p = rng.random(len(X))
        power = 0.06 + 0.94 * wave(p * 20 + t * (0.24 + rng.random(len(X))) * scale) ** 9
    elif mode == 11:
        p = wave(x * 0.6 + y * 0.42 + 0.3 * wave(0.2 * t) - t * 0.1)
    colors = palette_at(stops, p)
    return frame(
        brightness * ((1 - intensity) * np.array(stops[0]) + intensity * colors * power[:, None])
    )


def visualize(mode, bands, stops, gain=1, t=0):
    bins = len(bands)
    bass, mid, high = [np.max(s) for s in np.array_split(bands, 3)]
    p = X
    power = bands[(X * bins).astype(int)]
    if mode == 0:
        power = np.clip((power + Y - 1) * 8 + 0.3, 0, 1)
        p = 1 - Y
    elif mode == 1:
        power = bass + 0 * X
        p = power
    elif mode == 2:
        p = (R - t * 0.55) % 1
        power = bass * wave(p)
    elif mode == 3:
        power = np.choose((3 * X).astype(int), [bass, mid, high])
    elif mode == 4:
        p = wave(X * 0.7 + 0.7 * mid + 0.6 * bass)
        power = 0 * X + max(bass, mid, high)
    elif mode == 5:
        power = 0 * X + max(0, (bass - 0.43) / 0.57) ** 2
        p = power
    return frame(palette_at(stops, p) * power[:, None] * gain)

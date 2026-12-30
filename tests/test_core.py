from itertools import combinations

import numpy as np
import open_aula_f75_api as aula
import pytest
from PIL import Image

from audio.loopback import Analyzer
from core import images
from core.editor import Editor
from core.layout import BLACK, HEIGHT, KEYS, NAMES, WIDTH, gradient
from effects.render import animate, visualize
from presets.storage import Library, document, parse, read, write
from profiles.windows import Switch


def test_layout():
    assert NAMES == tuple(aula.KEYS)
    assert len(set(light for _, light in aula.KEYS.values())) == 80
    assert KEYS[NAMES.index("SPACE")].width == 6.25
    assert KEYS[NAMES.index("UP")].x == KEYS[NAMES.index("DOWN")].x
    assert all(0 <= k.x <= WIDTH - k.width + 0.001 and 0 <= k.y <= HEIGHT - 1 + 0.001 for k in KEYS)
    for a, b in combinations(KEYS, 2):
        assert (
            a.x + a.width <= b.x + 0.001 or b.x + b.width <= a.x + 0.001 or abs(a.y - b.y) >= 0.999
        )


def test_history():
    e = Editor()
    e.selection = {0, 1, 2}
    e.gradient([(0, 0, 0), (255, 0, 0)], 0)
    assert e.colors[0] == BLACK[0] and e.colors[2] == (255, 0, 0)
    e.copy()
    e.selection = {3, 4, 5}
    e.paste()
    assert e.colors[:3] == e.colors[3:6]
    e.history()
    assert e.colors[3:] == BLACK[3:]
    e.history(True)
    assert e.colors[5] == (255, 0, 0)


def test_json(tmp_path):
    path = tmp_path / "file.json"
    preset = gradient([(1, 2, 3), (127, 88, 22)], 2)
    write(path, document("Мята", preset))
    assert parse(read(path)) == ("Мята", preset)
    broken = read(path)
    for v in ([256, 2, 3], [True, 1, 1], [1, 1], None):
        broken["keys"]["0"] = v
        with pytest.raises(ValueError):
            parse(broken)
    path.write_text("{")
    library = Library(path)
    assert library.warning
    library.save()
    assert next(tmp_path.glob("file.invalid-*.json")).read_text() == "{"
    assert not Library(path).warning


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "BMP", "WEBP"])
def test_image(tmp_path, fmt):
    path = tmp_path / "tile.img"
    c = (200, 40, 60)
    tile = Image.new("RGB", images.SIZE, c)
    tile.save(path, format=fmt)
    img = images.load(path)
    assert np.max(np.abs(np.array(images.sample(images.render(img))) - c)) <= 3
    path.write_bytes(b"broken")
    with pytest.raises(OSError):
        images.load(path)


def test_sampling():
    src = Image.new("RGBA", images.SIZE, (0, 0, 255))
    src.paste((255, 0, 0, 255), (0, 0, 400, images.SIZE[1]))
    assert images.sample(images.render(src, flip_x=True))[0] == (0, 0, 255)
    assert images.sample(images.render(src, angle=180))[0] == (0, 0, 255)
    assert images.sample(images.render(src, dx=2))[0] == (0, 0, 0)
    src.putpixel((25, 25), (0, 255, 0, 255))
    assert images.sample(src)[0] == (0, 255, 0)
    assert images.sample(src, True)[0] == (255, 0, 0)


def test_switch():
    switch = Switch()
    rules = [["GAME.exe", "Amber", 1], [r"C:\Game.exe", "Spider", 4]]

    def poll(name, t):
        return switch.poll(name, rules, "Off", 2, t)

    assert poll("C:/Game.exe", 0) is None
    assert poll("other.exe", 1) is None
    assert poll("C:/Game.exe", 2) is None
    assert poll("C:/Game.exe", 4) == "Spider"
    assert poll("C:/Game.exe", 7) is None
    assert poll("D:/game.exe", 8) is None
    assert poll("D:/game.exe", 10) == "Amber"
    assert poll("other.exe", 11) is None
    assert poll("other.exe", 13) == "Off"


@pytest.mark.parametrize("freq,zone", [(95, 0), (800, 1), (7600, 2)])
def test_fft(freq, zone):
    analyzer = Analyzer(48000)
    tone = 0.12 * np.sin(2 * np.pi * freq * np.arange(2048) / 48000)
    levels = analyzer.update(tone)
    assert levels.argmax() // 10 == zone
    assert 0 < analyzer.update(tone * 0).max() < levels.max()


def test_previews():
    palette = [(255, 0, 0), (10, 240, 100)]
    for mode in range(12):
        colors = animate(mode, 1, palette)
        assert np.shape(colors) == (80, 3)
        if mode:
            assert colors != animate(mode, 1.3, palette)
    for mode in range(6):
        assert visualize(mode, np.zeros(30), palette) == BLACK
        assert visualize(mode, np.ones(30), palette) != BLACK


@pytest.mark.parametrize(
    "bad", [{"palette": ["xyz"]}, {"delay": None}, {"rules": [None]}, {"auto": 1}]
)
def test_bad_settings(tmp_path, bad):
    path = tmp_path / "studio.json"
    lib = Library(path)
    lib.settings = bad
    lib.save()
    assert Library(path).warning


def test_cs_background_migration(tmp_path):
    path = tmp_path / "studio.json"
    lib = Library(path)
    name = "Counter-Strike"
    colors = lib.items[name]
    assert colors.count((0, 0, 0)) == 70
    lib.items[name] = tuple((19, 26, 38) if c == (0, 0, 0) else c for c in colors)
    lib.save()
    assert Library(path).items[name] == colors
    lib.items[name] = BLACK
    lib.save()
    assert Library(path).items[name] == BLACK

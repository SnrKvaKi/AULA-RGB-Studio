"""Resample the same composited canvas shown in the editor."""

from math import cos, radians, sin

from PIL import Image, ImageEnhance, ImageOps, ImageStat

from core.layout import HEIGHT, KEYS, WIDTH

PITCH = 50
SIZE = (round(WIDTH * PITCH), round(HEIGHT * PITCH))


def load(path):
    with Image.open(path, formats=["PNG", "JPEG", "BMP", "WEBP"]) as source:
        if source.width * source.height > 32000000:
            raise ValueError("32 MP max")
        source.thumbnail((2400, 2400))
        return ImageOps.exif_transpose(source).convert("RGBA")


def adjust(image, brightness=100, saturation=100, contrast=100):
    for tool, value in [
        (ImageEnhance.Brightness, brightness),
        (ImageEnhance.Color, saturation),
        (ImageEnhance.Contrast, contrast),
    ]:
        if value != 100:
            image = tool(image).enhance(value / 100)
    return image


def render(image, dx=0, dy=0, zoom=1, angle=0, flip_x=False, flip_y=False):
    w, h = image.size
    a = radians(angle)
    factor = zoom * min(SIZE[0] / w, SIZE[1] / h)
    x, y = SIZE[0] / 2 + dx * PITCH, SIZE[1] / 2 + dy * PITCH
    c, s = cos(a) / factor, sin(a) / factor
    u, v = (-1 if flip_x else 1), (-1 if flip_y else 1)
    return image.transform(
        SIZE,
        Image.Transform.AFFINE,
        (
            u * c,
            u * s,
            w / 2 - u * (c * x + s * y),
            -v * s,
            v * c,
            h / 2 + v * (s * x - c * y),
        ),
        Image.Resampling.BILINEAR,
    )


def sample(canvas, average=False):
    im = Image.new("RGB", SIZE)
    im.paste(canvas, mask=canvas.getchannel("A"))

    def color(k):
        x, y = k.center
        if not average:
            return im.getpixel((int(x * PITCH), int(y * PITCH)))
        box = tuple(
            round(i * PITCH) for i in (k.x + 0.05, k.y + 0.05, k.x + k.width - 0.05, k.y + 0.95)
        )
        return tuple(round(i) for i in ImageStat.Stat(im.crop(box)).mean)

    return tuple(map(color, KEYS))

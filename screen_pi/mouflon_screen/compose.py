"""Turns the received image into a frame for the display, and draws the offline page.

All in memory. The paper colour is the garden App's aged taupe, so the margins
around a portrait page on a landscape screen look like more of the same paper.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import texts

# Same as the garden App's vintage.PAPER; the screen Pi does not import the App.
PAPER = (214, 203, 186)
INK = (74, 58, 44)
INK_SOFT = (122, 104, 86)
FONT = Path(__file__).resolve().parent.parent / "fonts" / "IMFellEnglish-Regular.ttf"
MAX_SIDE = 4096  # 4096x4096 RGB is 48 MB, safe on 1 GB of RAM


def decode(data: bytes) -> Image.Image:
    """Opens a PNG or JPEG safely: size checked before the pixels are decoded."""
    from .ha import BadImage

    try:
        image = Image.open(io.BytesIO(data))
        if image.format not in ("PNG", "JPEG"):
            raise BadImage(f"unexpected image format {image.format}")
        width, height = image.size
        if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
            raise BadImage(f"image size {width}x{height} out of bounds")
        image.load()
    except BadImage:
        raise
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise BadImage(f"cannot decode the image: {error}") from None
    if image.mode in ("RGBA", "LA", "P", "PA"):
        image = image.convert("RGBA")
        backdrop = Image.new("RGBA", image.size, (*PAPER, 255))
        image = Image.alpha_composite(backdrop, image)
    return image.convert("RGB")


def fit(image: Image.Image, size: tuple[int, int], paper=PAPER) -> Image.Image:
    """Scales the page to fit the screen, centred, with paper-coloured margins."""
    width, height = size
    scale = min(width / image.width, height / image.height)
    new_size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    resized = (
        image
        if new_size == image.size
        else image.resize(new_size, Image.Resampling.LANCZOS)
    )
    frame = Image.new("RGB", size, paper)
    frame.paste(resized, ((width - new_size[0]) // 2, (height - new_size[1]) // 2))
    return frame


def _font(size: int):
    try:
        return ImageFont.truetype(str(FONT), size)
    except OSError:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:  # Pillow < 10.1
            return ImageFont.load_default()


def _centred(draw: ImageDraw.ImageDraw, y: int, width: int, line: str, font, fill):
    left, top, right, bottom = draw.textbbox((0, 0), line, font=font)
    x = (width - (right - left)) // 2 - left
    draw.text((x, y - top), line, font=font, fill=fill)
    return bottom - top


def offline_page(
    size: tuple[int, int], language: str, reason: str, since: str
) -> Image.Image:
    """A calm, static page: no animation, and it only changes when the reason does."""
    width, height = size
    page = Image.new("RGB", size, PAPER)
    draw = ImageDraw.Draw(page)
    base = min(width, height)
    title = _font(max(12, base // 9))
    body = _font(max(10, base // 22))
    small = _font(max(9, base // 30))
    y = int(height * 0.38)
    y += _centred(draw, y, width, texts.text(language, "title"), title, INK)
    y += base // 18
    rule = base // 5
    draw.line(((width - rule) // 2, y, (width + rule) // 2, y), fill=INK_SOFT, width=1)
    y += base // 18
    y += _centred(draw, y, width, texts.text(language, reason), body, INK_SOFT)
    y += base // 30
    _centred(draw, y, width, texts.text(language, "since", time=since), small, INK_SOFT)
    return page

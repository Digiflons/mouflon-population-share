import io

import pytest
from mouflon_screen import compose, display, texts
from mouflon_screen.config import parse
from mouflon_screen.ha import BadImage
from PIL import Image

from .conftest import png


def test_portrait_page_fits_a_landscape_screen_with_paper_margins():
    page = compose.decode(png((480, 800), (10, 20, 30)))
    frame = compose.fit(page, (1920, 1080))
    assert frame.size == (1920, 1080)
    assert frame.getpixel((10, 540)) == compose.PAPER
    assert frame.getpixel((1909, 540)) == compose.PAPER
    assert frame.getpixel((960, 540)) == (10, 20, 30)
    # 480x800 scaled to height 1080 is 648 wide, centred.
    assert frame.getpixel((960 - 320, 540)) == (10, 20, 30)
    assert frame.getpixel((960 - 330, 540)) == compose.PAPER


def test_same_shape_needs_no_margins():
    frame = compose.fit(compose.decode(png((480, 800))), (480, 800))
    assert frame.getpixel((0, 0)) == (30, 90, 60)


def test_transparency_lands_on_paper():
    buffer = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(buffer, format="PNG")
    assert compose.decode(buffer.getvalue()).getpixel((5, 5)) == compose.PAPER


@pytest.mark.parametrize(
    "data",
    [b"", b"not an image", png((5000, 10))],
)
def test_bad_images_are_refused(data):
    with pytest.raises(BadImage):
        compose.decode(data)


def test_gif_is_refused():
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buffer, format="GIF")
    with pytest.raises(BadImage):
        compose.decode(buffer.getvalue())


@pytest.mark.parametrize("language", ["fr", "en"])
@pytest.mark.parametrize("size", [(1920, 1080), (480, 800), (800, 480)])
def test_offline_page_is_calm_and_bilingual(language, size):
    page = compose.offline_page(size, language, "unreachable", "07:42")
    assert page.size == size
    assert page.getpixel((0, 0)) == compose.PAPER
    colours = page.getcolors(maxcolors=100_000)
    assert len(colours) > 2  # some text was drawn
    again = compose.offline_page(size, language, "unreachable", "07:42")
    assert again.tobytes() == page.tobytes()  # static: no clock, no animation


def test_every_reason_has_both_languages():
    reasons = ["unreachable", "unauthorized", "missing", "unavailable", "bad_image"]
    for language in ("fr", "en"):
        assert set(texts.TEXTS[language]) == set(texts.TEXTS["en"])
        for reason in reasons:
            assert texts.text(language, reason)
    assert texts.text("fr", "title") == "Écran hors ligne"
    assert texts.text("en", "title") == "Screen offline"


def test_font_is_bundled_with_its_licence():
    assert compose.FONT.exists()
    assert (compose.FONT.parent / "OFL-IMFellEnglish.txt").exists()


def fake_fb(tmp_path, width, height, bpp, stride=None):
    sysfs = tmp_path / "sys"
    sysfs.mkdir()
    (sysfs / "virtual_size").write_text(f"{width},{height}\n")
    (sysfs / "bits_per_pixel").write_text(f"{bpp}\n")
    if stride is not None:
        (sysfs / "stride").write_text(f"{stride}\n")
    device = tmp_path / "fb0"
    device.write_bytes(b"")
    return display.FramebufferDisplay(str(device), sysfs), device


def test_framebuffer_32_bits(tmp_path):
    fb, device = fake_fb(tmp_path, 4, 2, 32)
    assert fb.size() == (4, 2)
    fb.show(Image.new("RGB", (4, 2), (255, 128, 1)))
    assert device.read_bytes() == bytes([1, 128, 255, 0]) * 8


def test_framebuffer_16_bits_rgb565(tmp_path):
    fb, device = fake_fb(tmp_path, 3, 1, 16)
    frame = Image.new("RGB", (3, 1))
    frame.putpixel((0, 0), (255, 0, 0))
    frame.putpixel((1, 0), (0, 255, 0))
    frame.putpixel((2, 0), (0, 0, 255))
    fb.show(frame)
    assert device.read_bytes() == bytes([0x00, 0xF8, 0xE0, 0x07, 0x1F, 0x00])


def test_framebuffer_stride_padding(tmp_path):
    fb, device = fake_fb(tmp_path, 2, 2, 32, stride=12)
    fb.show(Image.new("RGB", (2, 2), (0, 0, 0)))
    assert len(device.read_bytes()) == 24


def test_framebuffer_refuses_a_wrong_frame(tmp_path):
    fb, _ = fake_fb(tmp_path, 4, 2, 32)
    with pytest.raises(display.DisplayError):
        fb.show(Image.new("RGB", (5, 2)))


def test_framebuffer_without_settings(tmp_path):
    with pytest.raises(display.DisplayError):
        display.FramebufferDisplay(str(tmp_path / "fb9"), tmp_path / "nothing")


def test_backends_are_plug_ins(tmp_path):
    out = tmp_path / "screen.png"
    cfg = parse(
        {
            "home_assistant_url": "http://10.0.0.2:8123",
            "display": "file",
            "file_output": str(out),
            "file_size": [800, 480],
        }
    )
    screen = display.create(cfg)
    screen.show(Image.new("RGB", screen.size(), compose.PAPER))
    assert Image.open(out).size == (800, 480)

    class Eink(display.Display):
        def size(self):
            return (480, 800)

        def show(self, frame):
            self.last = frame

    display.register("test-eink", lambda _cfg: Eink())
    try:
        eink = display.create(parse({**_raw(), "display": "test-eink"}))
        assert eink.size() == (480, 800)
    finally:
        display.BACKENDS.pop("test-eink")
    with pytest.raises(display.DisplayError):
        display.create(parse({**_raw(), "display": "nope"}))


def _raw():
    return {"home_assistant_url": "http://10.0.0.2:8123"}

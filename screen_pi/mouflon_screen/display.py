"""Display backends: where a finished frame goes.

Every backend has the same two methods, ``size()`` and ``show(frame)``. The program
never knows which one it drives, so the colour e-ink frame will be one more backend
registered here, with no change to the rest.

- ``hdmi``: the Linux framebuffer (``/dev/fb0``), no desktop and no browser.
- ``file``: writes a PNG; for trying the program on a computer and for tests.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageChops

if TYPE_CHECKING:
    from collections.abc import Callable

    from .config import Config


class DisplayError(Exception):
    pass


class Display(ABC):
    @abstractmethod
    def size(self) -> tuple[int, int]:
        """Width and height in pixels."""

    @abstractmethod
    def show(self, frame: Image.Image) -> None:
        """Shows an RGB frame of exactly ``size()``. Must not animate."""

    def close(self) -> None:  # noqa: B027 - optional for backends
        pass


BACKENDS: dict[str, Callable[[Config], Display]] = {}


def register(name: str, factory: Callable[[Config], Display]) -> None:
    BACKENDS[name] = factory


def create(config: Config) -> Display:
    try:
        factory = BACKENDS[config.display]
    except KeyError:
        known = ", ".join(sorted(BACKENDS))
        raise DisplayError(
            f"unknown display {config.display!r} (known: {known})"
        ) from None
    return factory(config)


class FileDisplay(Display):
    def __init__(self, path: str | Path, size: tuple[int, int]) -> None:
        if not str(path):
            raise DisplayError("the file display needs file_output")
        self._path = Path(path)
        self._size = size

    def size(self) -> tuple[int, int]:
        return self._size

    def show(self, frame: Image.Image) -> None:
        temporary = self._path.with_suffix(".tmp.png")
        frame.save(temporary, format="PNG")
        os.replace(temporary, self._path)


def _rgb565(frame: Image.Image) -> bytes:
    """Little-endian RGB565 with Pillow only (it has no packer for it)."""
    red, green, blue = frame.split()
    low = ImageChops.add(
        green.point(lambda v: ((v >> 2) & 0x07) << 5), blue.point(lambda v: v >> 3)
    )
    high = ImageChops.add(
        red.point(lambda v: (v >> 3) << 3), green.point(lambda v: v >> 5)
    )
    return Image.merge("LA", (low, high)).tobytes()


class FramebufferDisplay(Display):
    """Writes straight into the Linux framebuffer of the HDMI output."""

    def __init__(self, device: str = "/dev/fb0", sysfs: str | Path | None = None):
        self._device = device
        name = Path(device).name
        base = Path(sysfs) if sysfs else Path("/sys/class/graphics") / name
        try:
            width, height = (
                int(v) for v in (base / "virtual_size").read_text().split(",")
            )
            self._bpp = int((base / "bits_per_pixel").read_text())
            stride_file = base / "stride"
            self._stride = (
                int(stride_file.read_text())
                if stride_file.exists()
                else width * self._bpp // 8
            )
        except (OSError, ValueError) as error:
            raise DisplayError(
                f"cannot read the framebuffer settings of {device}: {error}"
            ) from None
        if self._bpp not in (16, 24, 32):
            raise DisplayError(f"unsupported framebuffer depth: {self._bpp} bits")
        self._size = (width, height)

    def size(self) -> tuple[int, int]:
        return self._size

    def encode(self, frame: Image.Image) -> bytes:
        if frame.size != self._size or frame.mode != "RGB":
            raise DisplayError("frame does not match the screen")
        if self._bpp == 32:
            rows = frame.tobytes("raw", "BGRX")
        elif self._bpp == 24:
            rows = frame.tobytes("raw", "BGR")
        else:
            rows = _rgb565(frame)
        width, height = self._size
        line = width * self._bpp // 8
        if self._stride == line:
            return rows
        padding = bytes(self._stride - line)
        return b"".join(
            rows[y * line : (y + 1) * line] + padding for y in range(height)
        )

    def show(self, frame: Image.Image) -> None:
        data = self.encode(frame)
        handle = os.open(self._device, os.O_WRONLY)
        try:
            os.lseek(handle, 0, os.SEEK_SET)
            view = memoryview(data)
            while view:
                written = os.write(handle, view)
                view = view[written:]
        finally:
            os.close(handle)


register("hdmi", lambda config: FramebufferDisplay(config.framebuffer))
register("file", lambda config: FileDisplay(config.file_output, config.file_size))

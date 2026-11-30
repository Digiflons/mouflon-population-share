"""The bundled bird library (epic MOUL-42): drawings, reference songs, IUCN status.

Everything is read from files inside the App image (``app/library/``), built by the
illustration pipeline in GitHub Actions. The Pi never fetches anything from the
internet.

Reference songs are third-party recordings of each species (xeno-canto). They are
**not** sound from the garden cameras, which is never kept.

Tap to listen (0.8.0): each dashboard tile has a fixed folder in the media folder
(``songs/tiles/last-bird``, ``songs/tiles/today-1`` ... ``today-6``) holding a copy of
its current bird's reference song, named after the bird. A tile's tap opens that
folder in Home Assistant's media browser with the "this device" player, so the song
plays on the phone or tablet showing the dashboard, through Home Assistant's own
authenticated media access.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

LIBRARY_DIR = Path(os.environ.get("MOUFLON_LIBRARY", "/opt/mouflon/library"))
MEDIA_DIR = Path(os.environ.get("MOUFLON_MEDIA_DIR", "/media/mouflon_population"))
MEDIA_SOURCE_PREFIX = "media-source://media_source/local/mouflon_population"
THREATENED = {
    "NT": "Near threatened",
    "VU": "Vulnerable",
    "EN": "Endangered",
    "CR": "Critically endangered",
}


TILE_FOLDERS = ("last-bird", *(f"today-{n}" for n in range(1, 7)))
_UNSAFE_NAME = re.compile(r"[^\w '\u2019-]+")


def tile_media_id(tile: str) -> str:
    return f"{MEDIA_SOURCE_PREFIX}/songs/tiles/{tile}"


def song_file_name(title: str, scientific: str) -> str:
    """A file name showing the bird's name in the media browser."""
    name = " ".join(_UNSAFE_NAME.sub(" ", title or "").split())[:80].strip()
    return f"{name or slug(scientific)}.mp3"


def slug(scientific: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", scientific.lower()).strip("_")


@dataclass(frozen=True)
class Entry:
    scientific: str
    common_name: str
    image: str | None
    credit: str | None
    iucn: str | None
    song: str | None
    song_credit: str | None
    song_url: str | None = None


class Library:
    def __init__(self, root: Path = LIBRARY_DIR, media_dir: Path = MEDIA_DIR):
        self.root = root
        self.media_dir = media_dir
        path = root / "catalogue.json"
        self._entries: dict[str, dict] = {}
        if path.exists():
            self._entries = json.loads(path.read_text(encoding="utf-8"))["species"]
        log.info(
            "Bird library: %d species, %d drawings, %d songs",
            len(self._entries),
            sum(1 for e in self._entries.values() if e.get("image")),
            sum(1 for e in self._entries.values() if e.get("song")),
        )

    def get(self, scientific: str) -> Entry | None:
        raw = self._entries.get(scientific)
        if raw is None:
            return None
        return Entry(
            scientific=scientific,
            common_name=raw.get("common_name", scientific),
            image=raw.get("image"),
            credit=raw.get("credit"),
            iucn=raw.get("iucn"),
            song=raw.get("song"),
            song_credit=raw.get("song_credit"),
            song_url=raw.get("song_url"),
        )

    def image_bytes(self, scientific: str) -> bytes | None:
        entry = self.get(scientific)
        if entry is None or not entry.image:
            return None
        path = self.root / "images" / entry.image
        return path.read_bytes() if path.is_file() else None

    def song_media_id(self, scientific: str) -> str | None:
        entry = self.get(scientific)
        if entry is None or not entry.song:
            return None
        return f"{MEDIA_SOURCE_PREFIX}/songs/{entry.song}"

    def place_tile_song(self, tile: str, scientific: str | None, title: str) -> bool:
        """Put the tile's current bird's reference song in the tile's folder.

        Only the library's own song file is copied, only into
        ``<media>/songs/tiles/<tile>/``; other files there are removed, so the folder
        always holds the current bird's song or nothing.
        """
        if tile not in TILE_FOLDERS:
            raise ValueError(f"unknown tile {tile!r}")
        entry = self.get(scientific) if scientific else None
        source = self.root / "songs" / entry.song if entry and entry.song else None
        if source is not None and not source.is_file():
            source = None
        folder = self.media_dir / "songs" / "tiles" / tile
        wanted = song_file_name(title, scientific) if source and scientific else None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            # Never follow a link out of the App's own tile folders.
            if folder.resolve() != self.media_dir.resolve() / "songs" / "tiles" / tile:
                log.warning("Song for the %s tile not placed (unexpected link)", tile)
                return False
            for old in folder.glob("*.mp3"):
                if old.name != wanted:
                    old.unlink()
            if wanted:
                target = folder / wanted
                data = source.read_bytes()
                if not target.is_file() or target.read_bytes() != data:
                    target.write_bytes(data)
        except OSError as error:
            log.warning("Song for the %s tile not placed (%s)", tile, error)
            return False
        return True

    def install_songs(self, media_dir: Path | None = None) -> int:
        """Copy the bundled reference songs into Home Assistant's media folder.

        Only files from the library are written, only under ``media_dir``; nothing
        else in the media folder is read or touched.
        """
        source = self.root / "songs"
        if not source.is_dir():
            return 0
        target = (media_dir or self.media_dir) / "songs"
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            log.warning("Reference songs not installed (%s)", error)
            return 0
        copied = 0
        for song in sorted(source.glob("*.mp3")):
            destination = target / song.name
            data = song.read_bytes()
            if not destination.is_file() or destination.read_bytes() != data:
                destination.write_bytes(data)
                copied += 1
        log.info("Reference songs ready in the media folder (%d updated)", copied)
        return copied

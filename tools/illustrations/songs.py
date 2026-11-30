"""Reference songs from xeno-canto (MOUL-48), run in GitHub Actions only.

One short reference recording per species of the bird library: third-party
recordings of each species, credited. Never sound from the garden cameras, which
is never kept (AGENTS.md rule 3).

- xeno-canto API v3 (``/api/3/recordings``) with the owner's key, read from the
  ``XENO_CANTO_API_KEY`` environment variable (a GitHub secret). The key is sent
  only to xeno-canto, only as the ``key`` parameter, and never printed: no URL is
  ever printed, and errors are reduced to their type and HTTP status.
- Choice: quality A first, then B; Europe first, then anywhere; a typical sound
  (a song, then a plain call, then a flight or alarm call; never preferring a
  night-migration call, begging call or wing noise); openly licensed (CC0, CC BY,
  CC BY-SA) before non-commercial; Western Europe before the rest of Europe; no
  other species in the background; a useful length. Never a no-derivatives (ND)
  licence (the clip is trimmed and normalised), never an unknown licence, never a
  restricted (hidden) file.
- Clip: the loudest 12 seconds, loudness-normalised, short fades, mono MP3.
- Pace: about one request per second, busy answers retried with backoff and
  Retry-After (``commons.get_bytes``), at most four searches per species name.
"""

from __future__ import annotations

import array
import hashlib
import os
import re
import subprocess
import urllib.error
import urllib.parse
from typing import TYPE_CHECKING

from commons import FetchFailed, OutOfTime, get_bytes, get_json

if TYPE_CHECKING:
    from pathlib import Path

API = "https://xeno-canto.org/api/3/recordings"
PER_PAGE = 100  # xeno-canto accepts 50 to 500
CLIP_SECONDS = 12
BITRATE = "48k"
# Western Europe, roughly: Iberia to Denmark, Ireland to the Alps' eastern edge.
WESTERN_EUROPE = (42.0, -10.5, 56.0, 16.0)  # lat min, lon min, lat max, lon max
# Searches tried in order until one gives a usable recording.
# Songs first (the newest recordings of many species are night-migration calls).
SEARCHES = (
    ("A", "area:europe type:song"),
    ("A", "area:europe"),
    ("B", "area:europe"),
    ("A", ""),
)
# Sound types that are not what a listener expects of the species.
ATYPICAL = ("nocturnal", "begging", "wing", "subsong", "imitation", "distress")
# Licences the App may bundle (personal, non-commercial project, AGENTS.md rule 7).
OPEN = ("cc0", "by", "by-sa")
NON_COMMERCIAL = ("by-nc", "by-nc-sa")
LABELS = {
    "cc0": "CC0",
    "by": "CC BY",
    "by-sa": "CC BY-SA",
    "by-nc": "CC BY-NC",
    "by-nc-sa": "CC BY-NC-SA",
}


class KeyMissing(Exception):
    """No xeno-canto key in the environment: the songs step cannot run."""


def licence_code(url: str) -> str | None:
    """'cc0', 'by', 'by-sa', 'by-nc', 'by-nc-sa', or None (ND, unknown, missing)."""
    text = (url or "").lower()
    if "/publicdomain/zero/" in text or "/publicdomain/mark/" in text:
        return "cc0"
    match = re.search(r"/licenses/([a-z-]+)/", text)
    if not match:
        return None
    code = match.group(1)
    return code if code in OPEN + NON_COMMERCIAL else None


def licence_label(url: str) -> str:
    code = licence_code(url)
    version = re.search(r"/(\d+(?:\.\d+)?)/?$", (url or "").strip())
    if code is None:
        return "unknown licence"
    return LABELS[code] + (f" {version.group(1)}" if version else "")


def is_open(url: str) -> bool:
    """Compatible with the shareable copy and the iOS companion (CC0/BY/BY-SA)."""
    return licence_code(url) in OPEN


def full_url(value: str) -> str:
    value = (value or "").strip()
    return "https:" + value if value.startswith("//") else value


def _number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def in_western_europe(recording: dict) -> bool:
    lat = _number(recording.get("lat"))
    lon = _number(recording.get("lon", recording.get("lng")))
    if lat is None or lon is None:
        return False
    lat_min, lon_min, lat_max, lon_max = WESTERN_EUROPE
    return lat_min <= lat <= lat_max and lon_min <= lon <= lon_max


def seconds(length: str) -> float:
    """'1:23' or '0:08' → seconds; unknown → 0."""
    try:
        parts = [int(p) for p in str(length or "").split(":")]
    except ValueError:
        return 0.0
    total = 0
    for part in parts:
        total = total * 60 + part
    return float(total)


def usable(recording: dict) -> bool:
    return bool(
        licence_code(recording.get("lic", ""))
        and full_url(recording.get("file", "")).startswith("https://")
        and seconds(recording.get("length")) >= 6
    )


def typicality(kind: str) -> int:
    """0 song, 1 call, 2 flight or alarm call, 3 anything else (night-migration
    calls, begging, wing noise, unknown)."""
    parts = [p.strip() for p in (kind or "").lower().split(",") if p.strip()]
    if not parts or all(any(a in p for a in ATYPICAL) for p in parts):
        return 3
    usual = [p for p in parts if not any(a in p for a in ATYPICAL)]
    if "song" in usual:
        return 0
    if "call" in usual:
        return 1
    if any("call" in p for p in usual):
        return 2
    return 3


def rank(recording: dict) -> tuple:
    """Smaller is better (see the module docstring for the order)."""
    length = seconds(recording.get("length"))
    background = [b for b in recording.get("also") or [] if b]
    return (
        {"A": 0, "B": 1}.get(recording.get("q"), 2),
        typicality(recording.get("type", "")),
        0 if is_open(recording.get("lic", "")) else 1,
        0 if in_western_europe(recording) else 1,
        len(background),
        0 if 10 <= length <= 90 else 1,
        1 if str(recording.get("playback-used", "")).lower() == "yes" else 0,
        int(recording.get("id") or 0) * -1,  # newer first, stable order
    )


def best(recordings: list[dict]) -> dict | None:
    candidates = [r for r in recordings if usable(r)]
    return min(candidates, key=rank) if candidates else None


def query(scientific: str, quality: str, extra: str) -> str:
    genus, _, epithet = scientific.partition(" ")
    words = [f"gen:{genus}", f"sp:{epithet}", "grp:birds", f"q:{quality}", "len:6-300"]
    return " ".join(words + ([extra] if extra else []))


def search(scientific: str, quality: str, extra: str, key: str) -> list[dict]:
    """One page of recordings. The URL holds the key: it is never printed."""
    url = (
        API
        + "?"
        + urllib.parse.urlencode(
            {
                "query": query(scientific, quality, extra),
                "per_page": PER_PAGE,
                "key": key,
            }
        )
    )
    return get_json(url).get("recordings", []) or []


# The library's name (BirdNET's taxonomy) → the name xeno-canto files it under.
XENO_CANTO_NAMES = {"Corvus monedula": ("Coloeus monedula",)}


def choose(scientific: str, key: str) -> dict | None:
    for name in (scientific, *XENO_CANTO_NAMES.get(scientific, ())):
        for quality, extra in SEARCHES:
            found = best(search(name, quality, extra, key))
            if found:
                return found
    return None


def safe_reason(error: Exception) -> str:
    """Type and HTTP status only: never a URL (it holds the key) or a header."""
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code}"
    if isinstance(error, FetchFailed):
        return "busy, retry later"
    return type(error).__name__


# --- clip --------------------------------------------------------------------------

ANALYSIS_RATE = 8000
FRAME_S = 0.25


def loudest_start(raw: Path, clip_seconds: float = CLIP_SECONDS) -> float:
    """Start (s) of the loudest clip_seconds of the recording, so the clip holds
    the bird rather than the silence before it. Decoded at low rate, in memory."""
    pcm = subprocess.run(
        [
            *("ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(raw)),
            *("-ac", "1", "-ar", str(ANALYSIS_RATE), "-f", "s16le", "-"),
        ],
        check=True,
        capture_output=True,
    ).stdout
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    return loudest_window(samples, ANALYSIS_RATE, clip_seconds)


def loudest_window(samples, rate: int, clip_seconds: float) -> float:
    frame = int(rate * FRAME_S)
    energies = [
        sum(s * s for s in samples[i : i + frame])
        for i in range(0, len(samples), frame)
    ]
    width = max(1, int(clip_seconds / FRAME_S))
    if len(energies) <= width:
        return 0.0
    window = sum(energies[:width])
    best_sum, best_index = window, 0
    for index in range(1, len(energies) - width + 1):
        window += energies[index + width - 1] - energies[index - 1]
        if window > best_sum:
            best_sum, best_index = window, index
    return best_index * FRAME_S


def make_clip(raw: Path, clip: Path, start: float) -> None:
    fade_out = CLIP_SECONDS - 1
    subprocess.run(
        [
            *("ffmpeg", "-nostdin", "-loglevel", "error", "-y"),
            *("-ss", f"{start:.2f}", "-t", str(CLIP_SECONDS), "-i", str(raw)),
            "-af",
            "highpass=f=150,loudnorm=I=-16:TP=-1.5:LRA=11,"
            f"afade=t=in:d=0.3,afade=t=out:st={fade_out}:d=1",
            *("-ac", "1", "-ar", "44100", "-b:a", BITRATE, "-map_metadata", "-1"),
            str(clip),
        ],
        check=True,
    )


# --- step --------------------------------------------------------------------------


def manifest_entry(scientific: str, rec: dict, clip: Path, today: str) -> dict:
    licence = full_url(rec.get("lic", ""))
    return {
        "species": scientific,
        "file": clip.name,
        "xeno_canto_id": str(rec.get("id")),
        "recordist": rec.get("rec"),
        "licence": licence,
        "licence_label": licence_label(licence),
        "open_licence": is_open(licence),
        "url": f"https://xeno-canto.org/{rec.get('id')}",
        "quality": rec.get("q"),
        "type": rec.get("type"),
        "country": rec.get("cnt"),
        "western_europe": in_western_europe(rec),
        "fetched": today,
        "sha256": hashlib.sha256(clip.read_bytes()).hexdigest(),
    }


FETCH_ERRORS = (OSError, ValueError, FetchFailed, subprocess.CalledProcessError)


def run(work: Path, species: list[str], today: str, slug, log=print) -> dict:
    """Fetch one clip per species into work/songs; returns the counts."""
    key = os.environ.get("XENO_CANTO_API_KEY", "").strip()
    if not key:
        raise KeyMissing("XENO_CANTO_API_KEY is not set")
    out = work / "songs"
    raw_dir = work / "songs-raw"
    out.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest, missing, failed, not_attempted = [], [], {}, []
    names = sorted(species)
    for position, scientific in enumerate(names, 1):
        prefix = f"[{position}/{len(names)}] {scientific} — song:"
        try:
            rec = choose(scientific, key)
            if rec is None:
                missing.append(scientific)
                log(f"{prefix} missing", flush=True)
                continue
            raw = raw_dir / f"{slug(scientific)}.audio"
            raw.write_bytes(get_bytes(full_url(rec["file"]), max_bytes=60_000_000))
            clip = out / f"{slug(scientific)}.mp3"
            make_clip(raw, clip, loudest_start(raw))
            raw.unlink()
        except OutOfTime:
            not_attempted = names[position - 1 :]
            log(f"songs: time limit near, {len(not_attempted)} not attempted")
            break
        except FETCH_ERRORS as error:
            failed[scientific] = safe_reason(error)
            log(f"{prefix} failed ({failed[scientific]})", flush=True)
            if len(failed) >= 5 and not manifest:
                log("songs: xeno-canto not usable right now, stopping")
                not_attempted = names[position:]
                break
            continue
        manifest.append(manifest_entry(scientific, rec, clip, today))
        log(f"{prefix} found ({manifest[-1]['licence_label']})", flush=True)
    return {
        "manifest": manifest,
        "missing": missing,
        "failed": failed,
        "not_attempted": not_attempted,
        "total": len(names),
    }


def coverage_report(result: dict) -> str:
    manifest = result["manifest"]
    by_licence: dict[str, int] = {}
    for song in manifest:
        by_licence[song["licence_label"]] = by_licence.get(song["licence_label"], 0) + 1
    open_count = sum(1 for s in manifest if s["open_licence"])
    lines = [
        "# Reference songs — coverage",
        "",
        "Third-party reference recordings of each species from xeno-canto (never "
        "garden sound). One clip per species, 12 s, loudness-normalised.",
        "",
        f"- species in the library: **{result['total']}**",
        f"- with a song: **{len(manifest)}**",
        f"  - openly licensed (CC0, CC BY, CC BY-SA; shareable copy and iOS "
        f"companion): **{open_count}**",
        f"  - non-commercial (CC BY-NC, CC BY-NC-SA; garden App only): "
        f"**{len(manifest) - open_count}**",
        f"  - quality A: **{sum(1 for s in manifest if s['quality'] == 'A')}**, "
        f"recorded in Western Europe: "
        f"**{sum(1 for s in manifest if s['western_europe'])}**",
        f"- no usable recording: **{len(result['missing'])}**",
        f"- failed, retry later: **{len(result['failed'])}**",
        f"- not attempted (time limit): **{len(result['not_attempted'])}**",
        "",
        "## By licence",
        "",
    ]
    lines += [f"- {label}: {count}" for label, count in sorted(by_licence.items())]
    lines += ["", "## No usable recording", ""]
    lines += [f"- {name}" for name in result["missing"]] or ["- none"]
    if result["failed"]:
        lines += ["", "## Failed, retry later", ""]
        lines += [f"- {name} ({why})" for name, why in sorted(result["failed"].items())]
    if result["not_attempted"]:
        lines += ["", "## Not attempted", ""]
        lines += [f"- {name}" for name in result["not_attempted"]]
    return "\n".join(lines) + "\n"

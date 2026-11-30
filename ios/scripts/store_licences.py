"""Keeps only store-compatible reference songs in the companion's copy of the library.

The companion is distributed to the owner through TestFlight, but every part it
bundles must stay compatible with a possible free App Store release (owner's goal,
MOUL-63). Engravings are public domain and fonts OFL; xeno-canto songs carry the
recordist's Creative Commons licence. Songs under a non-commercial (NC) or
no-derivatives (ND) licence, or an unknown one, are removed from the copy and
listed; the garden App's library is not touched.

Usage: python3 store_licences.py <copied-library-dir>
"""

import json
import re
import sys
from pathlib import Path

COMPATIBLE = "compatible"


def song_licence_status(credit: str) -> str:
    """'compatible', or 'flagged:<reason>' for a song credit's licence."""
    text = (credit or "").upper()
    if "PUBLIC DOMAIN" in text or "CC0" in text or "/PUBLICDOMAIN/" in text:
        return COMPATIBLE
    match = re.search(r"CC (BY[A-Z-]*)|/LICENSES/(BY[A-Z-]*)/", text)
    if not match:
        return "flagged:unknown"
    terms = (match.group(1) or match.group(2)).split("-")
    if "ND" in terms:
        return "flagged:no-derivatives"
    if "NC" in terms:
        return "flagged:non-commercial"
    return COMPATIBLE


def filter_library(library: Path) -> dict:
    """Drops incompatible songs from a copied library; returns the audit."""
    path = library / "catalogue.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    kept, flagged = [], {}
    for name, entry in data["species"].items():
        if not entry.get("song"):
            continue
        status = song_licence_status(entry.get("song_credit", ""))
        if status == COMPATIBLE:
            kept.append(name)
            continue
        flagged[name] = status
        (library / "songs" / entry["song"]).unlink(missing_ok=True)
        entry.pop("song")
        for key in ("song_credit", "song_url", "song_licence_url"):
            entry.pop(key, None)
    path.write_text(
        json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {"kept": sorted(kept), "flagged": dict(sorted(flagged.items()))}


if __name__ == "__main__":
    audit = filter_library(Path(sys.argv[1]))
    print(
        f"songs: {len(audit['kept'])} store-compatible kept, "
        f"{len(audit['flagged'])} removed from the companion's copy"
    )
    for name, status in audit["flagged"].items():
        print(f"  {name}: {status.removeprefix('flagged:')}")

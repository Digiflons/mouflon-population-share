"""Store-compatible songs in the iOS companion's copy of the library (MOUL-63)."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "store_licences", ROOT / "ios/scripts/store_licences.py"
)
store = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(store)


@pytest.mark.parametrize(
    ("credit", "status"),
    [
        ("A. Recordist, xeno-canto XC1, CC BY 4.0", "compatible"),
        ("A. Recordist, xeno-canto XC2, CC BY-SA 4.0", "compatible"),
        ("A. Recordist, xeno-canto XC3, CC BY-NC-SA 4.0", "flagged:non-commercial"),
        ("A. Recordist, xeno-canto XC4, CC BY-NC 4.0", "flagged:non-commercial"),
        ("A. Recordist, xeno-canto XC5, CC BY-NC-ND 4.0", "flagged:no-derivatives"),
        ("https://creativecommons.org/licenses/by-nd/4.0/", "flagged:no-derivatives"),
        ("https://creativecommons.org/licenses/by/4.0/", "compatible"),
        ("https://creativecommons.org/publicdomain/zero/1.0/", "compatible"),
        ("A. Recordist, xeno-canto XC6", "flagged:unknown"),
        ("", "flagged:unknown"),
    ],
)
def test_song_licence_status(credit, status):
    assert store.song_licence_status(credit) == status


def test_filter_removes_only_incompatible_songs(tmp_path):
    (tmp_path / "songs").mkdir()
    for name in ("a.mp3", "b.mp3"):
        (tmp_path / "songs" / name).write_bytes(b"x")
    catalogue = {
        "species": {
            "Alpha alpha": {"song": "a.mp3", "song_credit": "R, XC1, CC BY 4.0"},
            "Beta beta": {"song": "b.mp3", "song_credit": "R, XC2, CC BY-NC-SA 4.0"},
            "Gamma gamma": {"image": "g.jpg"},
        }
    }
    (tmp_path / "catalogue.json").write_text(json.dumps(catalogue))
    audit = store.filter_library(tmp_path)
    assert audit == {
        "kept": ["Alpha alpha"],
        "flagged": {"Beta beta": "flagged:non-commercial"},
    }
    left = json.loads((tmp_path / "catalogue.json").read_text())["species"]
    assert "song" not in left["Beta beta"]
    assert left["Alpha alpha"]["song"] == "a.mp3"
    assert sorted(p.name for p in (tmp_path / "songs").iterdir()) == ["a.mp3"]


def test_the_engravings_in_the_library_are_public_domain():
    data = json.loads((ROOT / "app/library/catalogue.json").read_text())
    plates = [e["credit"] for e in data["species"].values() if e.get("image")]
    assert plates
    assert all("Public domain" in c for c in plates)

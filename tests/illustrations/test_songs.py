"""Offline tests for the reference songs step (MOUL-48): xeno-canto API v3, the
choice of one recording per species, licences, and the key never being printed.
Reference songs are third-party recordings of each species, never garden sound."""

import importlib
import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools" / "illustrations"
KEY = "test-key-never-shown"


@pytest.fixture
def songs(monkeypatch):
    sys.path.insert(0, str(TOOLS))
    for name in ("commons", "songs", "install"):
        sys.modules.pop(name, None)
    try:
        module = importlib.import_module("songs")
        yield module
    finally:
        for name in ("commons", "songs", "install"):
            sys.modules.pop(name, None)
        sys.path.remove(str(TOOLS))


def rec(number, **fields):
    base = {
        "id": str(number),
        "rec": f"Recordist {number}",
        "cnt": "France",
        "lat": "48.1",
        "lon": "2.3",
        "type": "song",
        "file": f"https://xeno-canto.org/{number}/download",
        "lic": "//creativecommons.org/licenses/by-nc-sa/4.0/",
        "q": "A",
        "length": "0:40",
        "also": [],
    }
    return {**base, **fields}


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("//creativecommons.org/publicdomain/zero/1.0/", "cc0"),
        ("//creativecommons.org/licenses/by/4.0/", "by"),
        ("//creativecommons.org/licenses/by-sa/4.0/", "by-sa"),
        ("//creativecommons.org/licenses/by-nc/4.0/", "by-nc"),
        ("//creativecommons.org/licenses/by-nc-sa/4.0/", "by-nc-sa"),
        ("//creativecommons.org/licenses/by-nc-nd/4.0/", None),
        ("//creativecommons.org/licenses/by-nd/4.0/", None),
        ("", None),
        ("all rights reserved", None),
    ],
)
def test_only_licences_that_allow_trimming_and_redistribution(songs, url, code):
    assert songs.licence_code(url) == code
    assert songs.is_open(url) == (code in ("cc0", "by", "by-sa"))


def test_labels(songs):
    assert songs.licence_label("//creativecommons.org/licenses/by-sa/4.0/") == (
        "CC BY-SA 4.0"
    )
    assert songs.licence_label("//creativecommons.org/publicdomain/zero/1.0/") == (
        "CC0 1.0"
    )


def test_choice_prefers_quality_then_open_licence_then_western_europe(songs):
    nd = rec(1, lic="//creativecommons.org/licenses/by-nc-nd/4.0/")
    hidden = rec(2, file="")
    quality_b_open = rec(3, q="B", lic="//creativecommons.org/licenses/by/4.0/")
    a_nc_far = rec(4, lat="60.0", lon="25.0")
    a_nc_west = rec(5)
    by_sa = "//creativecommons.org/licenses/by-sa/4.0/"
    a_open_far = rec(6, lat="60.0", lon="25.0", lic=by_sa)
    assert songs.best([nd, hidden]) is None
    assert songs.best([nd, quality_b_open, a_nc_far])["id"] == "4"
    assert songs.best([a_nc_far, a_nc_west])["id"] == "5"
    assert songs.best([a_nc_west, a_open_far])["id"] == "6"


def test_choice_prefers_a_song_without_other_birds(songs):
    call = rec(7, type="call")
    busy = rec(8, also=["Parus major"])
    clean = rec(9)
    assert songs.best([call, busy, clean])["id"] == "9"
    assert songs.best([call, busy])["id"] == "8"
    # A typical sound beats an open licence: no night-migration call for a
    # blackbird just because it is CC0.
    cc0 = "//creativecommons.org/publicdomain/zero/1.0/"
    night = rec(15, type="nocturnal flight call", lic=cc0)
    alarm = rec(16, type="alarm call", lic=cc0)
    plain_call = rec(17, type="call, flight call")
    assert songs.best([night, alarm, plain_call])["id"] == "17"
    assert songs.best([night, alarm])["id"] == "16"
    assert songs.typicality("song, call") == 0
    assert songs.typicality("begging call, flight call") == 2
    assert songs.typicality("wingbeats") == 3
    assert songs.typicality("") == 3
    assert songs.best([rec(10, length="0:03")]) is None


def test_query_uses_api_v3_tags(songs):
    q = songs.query("Turdus merula", "A", "area:europe")
    assert q == "gen:Turdus sp:merula grp:birds q:A len:6-300 area:europe"


def test_search_sends_the_key_only_as_a_parameter_to_xeno_canto(songs, monkeypatch):
    seen = []
    monkeypatch.setattr(songs, "get_json", lambda url: seen.append(url) or {})
    assert songs.search("Turdus merula", "A", "", KEY) == []
    parts = urllib.parse.urlsplit(seen[0])
    assert (parts.scheme, parts.hostname, parts.path) == (
        "https",
        "xeno-canto.org",
        "/api/3/recordings",
    )
    assert urllib.parse.parse_qs(parts.query)["key"] == [KEY]


def test_errors_never_show_the_url_or_the_key(songs):
    error = urllib.error.HTTPError(f"https://x.invalid/?key={KEY}", 401, "no", {}, None)
    assert songs.safe_reason(error) == "HTTP 401"
    assert KEY not in songs.safe_reason(ValueError(f"bad {KEY}"))


def test_no_key_means_no_request(songs, tmp_path, monkeypatch):
    monkeypatch.delenv("XENO_CANTO_API_KEY", raising=False)
    monkeypatch.setattr(songs, "get_json", lambda url: pytest.fail("fetched"))
    with pytest.raises(songs.KeyMissing):
        songs.run(tmp_path, ["Turdus merula"], "2026-11-28", str)


def test_run_makes_one_credited_clip_per_species(songs, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XENO_CANTO_API_KEY", KEY)
    answers = {
        "Turdus merula": [rec(11, lic="//creativecommons.org/licenses/by/4.0/")],
        "Pica pica": [],
        "Upupa epops": "error",
    }

    def fake_search(scientific, quality, extra, key):
        assert key == KEY
        answer = answers[scientific]
        if answer == "error":
            raise urllib.error.HTTPError(f"https://x/?key={key}", 404, "x", {}, None)
        return answer

    monkeypatch.setattr(songs, "search", fake_search)
    monkeypatch.setattr(songs, "get_bytes", lambda url, max_bytes: b"third-party")
    monkeypatch.setattr(songs, "loudest_start", lambda raw: 1.5)
    monkeypatch.setattr(
        songs, "make_clip", lambda raw, clip, start: clip.write_bytes(b"clip")
    )
    slug = lambda name: name.lower().replace(" ", "_")  # noqa: E731
    result = songs.run(tmp_path, list(answers), "2026-11-28", slug, log=print)
    [entry] = result["manifest"]
    assert entry["species"] == "Turdus merula"
    assert entry["file"] == "turdus_merula.mp3"
    assert entry["recordist"] == "Recordist 11"
    assert entry["xeno_canto_id"] == "11"
    assert entry["url"] == "https://xeno-canto.org/11"
    assert entry["licence"] == "https://creativecommons.org/licenses/by/4.0/"
    assert entry["licence_label"] == "CC BY 4.0"
    assert entry["open_licence"] is True
    assert result["missing"] == ["Pica pica"]
    assert result["failed"] == {"Upupa epops": "HTTP 404"}
    # The downloaded original is not kept, only the short clip.
    assert not list((tmp_path / "songs-raw").iterdir())
    report = songs.coverage_report(result)
    assert "with a song: **1**" in report
    assert "CC BY 4.0: 1" in report
    assert KEY not in capsys.readouterr().out + report + json.dumps(result)


def test_loudest_window_finds_the_bird(songs):
    rate = 100
    quiet, loud = [1] * (rate * 20), [500] * (rate * 12)
    samples = quiet + loud + quiet
    assert songs.loudest_window(samples, rate, 12) == pytest.approx(20, abs=0.25)
    assert songs.loudest_window([1] * rate, rate, 12) == 0.0


def test_install_refuses_no_derivatives_and_keeps_the_link(songs, tmp_path):
    install = importlib.import_module("install")
    (tmp_path / "songs").mkdir()
    for name in ("a_a.mp3", "b_b.mp3"):
        (tmp_path / "songs" / name).write_bytes(b"clip")
    target = tmp_path / "out"
    target.mkdir()
    catalogue = {"A a": {"common_name": "A"}, "B b": {"common_name": "B"}}
    manifest = [
        {
            "species": "A a",
            "file": "a_a.mp3",
            "recordist": "R",
            "xeno_canto_id": "12",
            "licence": "https://creativecommons.org/publicdomain/zero/1.0/",
        },
        {
            "species": "B b",
            "file": "b_b.mp3",
            "recordist": "R",
            "xeno_canto_id": "13",
            "licence": "https://creativecommons.org/licenses/by-nd/4.0/",
        },
        {"species": "Not in library", "file": "c.mp3", "licence": ""},
    ]
    assert install.add_songs(tmp_path, manifest, catalogue, target) == 1
    assert catalogue["A a"]["song_credit"] == "R, xeno-canto XC12, CC0 1.0"
    assert catalogue["A a"]["song_url"] == "https://xeno-canto.org/12"
    assert "song" not in catalogue["B b"]
    assert sorted(p.name for p in target.iterdir()) == ["a_a.mp3"]


def test_bundled_songs_are_credited_and_never_no_derivatives():
    catalogue = json.loads((ROOT / "app/library/catalogue.json").read_text())
    folder = ROOT / "app" / "library" / "songs"
    bundled = {e["song"] for e in catalogue["species"].values() if e.get("song")}
    assert {p.name for p in folder.glob("*")} == bundled
    for name, entry in catalogue["species"].items():
        if not entry.get("song"):
            continue
        credit = entry["song_credit"]
        assert "xeno-canto XC" in credit, name
        assert entry["song_url"].startswith("https://xeno-canto.org/"), name
        assert "ND" not in credit.split(", ")[-1], name
        assert (folder / entry["song"]).stat().st_size < 200_000, name


def test_a_renamed_genus_is_searched_under_xeno_cantos_name(songs, monkeypatch):
    asked = []

    def fake_search(name, quality, extra, key):
        asked.append(name)
        return [rec(14)] if name == "Coloeus monedula" else []

    monkeypatch.setattr(songs, "search", fake_search)
    assert songs.choose("Corvus monedula", KEY)["id"] == "14"
    assert asked[0] == "Corvus monedula"
    assert asked[-1] == "Coloeus monedula"
    assert len(asked) == len(songs.SEARCHES) + 1

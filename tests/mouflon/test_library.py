import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from mouflon_population import config, i18n, vintage
from mouflon_population.birdlog import BirdLog, LoggedDetection
from mouflon_population.gallery import Gallery
from mouflon_population.library import Library, tile_media_id
from mouflon_population.mqtt_publisher import Publisher, discovery_messages
from mouflon_population.rarity import (
    Confirmer,
    Observation,
    assess,
    garden_level,
    regional_level,
)
from PIL import Image

NOW = datetime(2026, 5, 10, 7, 0, tzinfo=UTC)


@pytest.fixture
def library(tmp_path):
    root = tmp_path / "library"
    (root / "images").mkdir(parents=True)
    (root / "songs").mkdir()
    (root / "images" / "turdus_merula.jpg").write_bytes(b"\xff\xd8blackbird")
    (root / "songs" / "turdus_merula.mp3").write_bytes(b"ID3song")
    catalogue = {
        "Turdus merula": {
            "common_name": "Eurasian Blackbird",
            "image": "turdus_merula.jpg",
            "credit": "Naumann, Band I, Tafel 1. Public domain, via Wikimedia Commons.",
            "iucn": "LC",
            "song": "turdus_merula.mp3",
            "song_credit": "A. Recordist, xeno-canto XC1, CC BY-SA 4.0",
        },
        "Streptopelia turtur": {"common_name": "European Turtle-Dove", "iucn": "VU"},
    }
    (root / "catalogue.json").write_text(json.dumps({"species": catalogue}))
    return Library(root)


class Recorder:
    def __init__(self):
        self.messages = []

    def publish(self, topic, payload, retain=False):
        self.messages.append((topic, payload, retain))

    def last(self, topic):
        return [p for t, p, _ in self.messages if t == topic][-1]


class TestRarity:
    def test_garden_levels(self):
        assert garden_level(True, 0, 3) == "new"
        assert garden_level(False, 2, 3) == "rare"
        assert garden_level(False, 3, 3) == "regular"

    def test_regional_level(self):
        assert regional_level(0.04, 0.1) == "unusual"
        assert regional_level(0.5, 0.1) == "usual"
        assert regional_level(None, 0.1) == "unknown"

    def test_tags_have_a_label_icon_colour_and_short_label_per_level(self):
        rarity = assess("new", "unusual", "NT").as_dict()
        assert rarity["labels"] == [
            "Nouveau pour le jardin",
            "Inhabituel en Belgique",
            "Quasi menacé",
        ]
        for tag in rarity["tags"]:
            assert tag["icon"].startswith("mdi:")
            assert tag["color"]
            assert len(tag["short"]) <= 12
        assert not assess("regular", "usual", "LC").is_rare

    def test_a_rare_candidate_needs_two_confident_detections(self):
        confirmer = Confirmer(0.75, timedelta(minutes=15))
        assert (
            confirmer.observe("Upupa epops", Observation(NOW, "Camera 1", 0.95)) == []
        )
        later = NOW + timedelta(minutes=20)
        assert (
            confirmer.observe("Upupa epops", Observation(later, "Camera 1", 0.9)) == []
        )
        weak = later + timedelta(minutes=1)
        assert (
            confirmer.observe("Upupa epops", Observation(weak, "Camera 1", 0.6)) == []
        )
        other = later + timedelta(minutes=2)
        confirmed = confirmer.observe(
            "Upupa epops", Observation(other, "Camera 2", 0.8)
        )
        assert [o.source for o in confirmed] == ["Camera 1", "Camera 2"]


class TestLibrary:
    def test_entries_images_and_songs(self, library, tmp_path):
        entry = library.get("Turdus merula")
        assert entry.credit.startswith("Naumann")
        assert library.image_bytes("Turdus merula") == b"\xff\xd8blackbird"
        assert library.image_bytes("Streptopelia turtur") is None
        assert library.song_media_id("Turdus merula") == (
            "media-source://media_source/local/mouflon_population/songs/turdus_merula.mp3"
        )
        media = tmp_path / "media"
        assert library.install_songs(media) == 1
        assert (media / "songs" / "turdus_merula.mp3").read_bytes() == b"ID3song"
        assert library.install_songs(media) == 0
        assert sorted(p.name for p in media.rglob("*") if p.is_file()) == [
            "turdus_merula.mp3"
        ]


class TestGallery:
    def test_last_bird_and_species_list(self, library):
        transport = Recorder()
        gallery = Gallery(Publisher(transport), library)
        detection = gallery.enrich(
            {"scientific_name": "Turdus merula", "common_name": "Eurasian Blackbird"}
        )
        assert detection["image"] == "image.mouflon_population_last_bird_drawing"
        assert detection["credit"].startswith("Naumann")
        assert detection["song"].endswith("turdus_merula.mp3")

        gallery.show_last("Turdus merula")
        assert transport.last("mouflon/image/last_bird_drawing") == b"\xff\xd8blackbird"

        species = [
            {
                "scientific_name": "Streptopelia turtur",
                "common_name": "European Turtle-Dove",
                "count": 1,
                "last_heard": NOW.isoformat(),
            },
            {
                "scientific_name": "Turdus merula",
                "common_name": "Eurasian Blackbird",
                "count": 4,
                "last_heard": (NOW - timedelta(minutes=5)).isoformat(),
            },
        ]
        rarity = {"Streptopelia turtur": assess("rare", "usual", "VU").as_dict()}
        gallery.show_species(species, rarity)
        items = json.loads(transport.last("mouflon/species_today"))["species"]
        assert [i["common_name"] for i in items] == [
            "European Turtle-Dove",
            "Eurasian Blackbird",
        ]
        assert items[0]["image"] is None
        assert items[0]["rarity"]["labels"] == ["Rare au jardin", "Vulnérable"]
        assert items[1]["image"] == "image.mouflon_population_today_2_drawing"
        placeholder = transport.last("mouflon/image/today_1_drawing")
        assert placeholder.startswith(b"\xff\xd8")  # drawn "Gravure à venir" card
        assert Image.open(io.BytesIO(placeholder)).getpixel((3, 3)) == pytest.approx(
            vintage.PAPER, abs=4
        )
        assert transport.last("mouflon/image/today_2_drawing") == b"\xff\xd8blackbird"

    def test_discovery_has_image_entities_rare_event_and_species_attributes(self):
        configs = {m.topic: json.loads(m.payload) for m in discovery_messages([])}
        prefix = "homeassistant"
        assert f"{prefix}/event/mouflon_population/rare_bird/config" in configs
        image = configs[f"{prefix}/image/mouflon_population/last_bird_drawing/config"]
        assert image["content_type"] == "image/jpeg"
        for n in range(1, 7):
            assert (
                f"{prefix}/image/mouflon_population/today_{n}_drawing/config" in configs
            )
        species = configs[f"{prefix}/sensor/mouflon_population/species_today/config"]
        assert species["json_attributes_topic"] == "mouflon/species_today"


def test_species_list_is_capped_and_most_recent_first(tmp_path):
    log = BirdLog(tmp_path / "log.sqlite")
    for minute in range(40):
        name = f"Species {minute:02d}"
        log.add(
            LoggedDetection(
                NOW + timedelta(minutes=minute), "Camera 1", name, name, 0.8
            )
        )
    species = log.day_species(NOW)
    assert len(species) == 30
    assert species[0]["scientific_name"] == "Species 39"


def test_bird_log_history_for_garden_rarity(tmp_path):
    log = BirdLog(tmp_path / "log.sqlite")
    assert log.history("Parus major", NOW - timedelta(days=365)) == (True, 0)
    for days_ago in (1, 1, 30, 400):
        when = NOW - timedelta(days=days_ago)
        log.add(LoggedDetection(when, "Camera 1", "Parus major", "Great Tit", 0.8))
    assert log.history("Parus major", NOW - timedelta(days=365)) == (False, 2)


def test_rarity_settings_are_validated(tmp_path):
    with pytest.raises(config.ConfigError):
        config.from_dict({"rare_min_confidence": 0.3, "min_confidence": 0.5}, tmp_path)


def test_placeholder_text_is_french_by_default_and_from_i18n():
    i18n.configure("fr")
    assert i18n.t("drawing_to_come") == "Gravure à venir"
    i18n.configure("en")
    assert i18n.t("drawing_to_come") == "Drawing to come"
    i18n.configure("fr")


def test_drawings_are_printed_on_aged_paper_with_a_soft_edge():
    plate = Image.new("RGB", (200, 260), (250, 250, 248))  # white plate paper
    plate.paste((40, 40, 40), (60, 80, 140, 180))  # the "bird"
    buffer = io.BytesIO()
    plate.save(buffer, "JPEG")
    out = Image.open(io.BytesIO(vintage.rendition(buffer.getvalue(), "Avis")))
    assert out.width > plate.width  # soft bleed all round
    assert out.height > plate.height
    corner = out.getpixel((2, 2))
    assert corner == pytest.approx(vintage.PAPER, abs=4)  # no white anywhere
    middle = out.getpixel((out.width // 2, out.height // 2))
    assert max(middle) < 80  # the drawing itself is kept


def test_unreadable_drawings_pass_through_unchanged():
    assert vintage.rendition(b"\xff\xd8not a jpeg", "x") == b"\xff\xd8not a jpeg"


def test_organic_edge_is_zero_on_every_border_and_irregular():
    mask = vintage.organic_mask((300, 400), seed=7, band=40)
    width, height = mask.size
    border = [mask.getpixel((x, 0)) for x in range(width)]
    border += [mask.getpixel((x, height - 1)) for x in range(width)]
    border += [mask.getpixel((0, y)) for y in range(height)]
    border += [mask.getpixel((width - 1, y)) for y in range(height)]
    assert max(border) <= 2
    assert mask.getpixel((150, 200)) == 255

    # Where the edge reaches half strength differs along a side: no straight line.
    def depth(y):
        return next(x for x in range(width) if mask.getpixel((x, y)) >= 128)

    depths = {depth(y) for y in range(80, 320, 10)}
    assert max(depths) - min(depths) >= 6


def test_tap_to_listen_data_speaker_hint_and_link(library):
    """MOUL-48, 0.8.0: what the "play the song" script and the legends read."""
    i18n.configure("fr")
    library._entries["Turdus merula"]["song_url"] = "https://xeno-canto.org/1"
    transport = Recorder()
    gallery = Gallery(Publisher(transport), library, song_player="media_player.salon")
    last = gallery.enrich({"scientific_name": "Turdus merula", "common_name": "M"})
    assert last["song_player"] == "media_player.salon"
    assert last["song_hint"] == "♪ Toucher pour écouter"
    assert last["song_url"] == "https://xeno-canto.org/1"
    gallery.show_species(
        [
            {"scientific_name": "Turdus merula", "common_name": "M", "count": 1},
            {"scientific_name": "Streptopelia turtur", "common_name": "T", "count": 1},
        ],
        {},
    )
    payload = json.loads(transport.last("mouflon/species_today"))
    assert payload["song_player"] == "media_player.salon"
    assert payload["song_no_player"].startswith("Aucune enceinte fixe")
    assert payload["species"][1]["song"] is None
    assert payload["species"][1]["song_hint"] == "Pas de chant de référence"
    i18n.configure("en_uk")
    try:
        quiet = Gallery(Publisher(Recorder()), library)
        assert quiet.player()["song_player"] is None
        assert quiet.extras("Turdus merula")["song_hint"] == "♪ Tap to listen"
    finally:
        i18n.configure("fr")


def test_song_player_must_be_a_media_player_or_empty(tmp_path):
    base = {"test_mode": True, "sources": []}
    assert config.from_dict(base, tmp_path).song_player == ""
    ok = config.from_dict({**base, "song_player": " media_player.kitchen "}, tmp_path)
    assert ok.song_player == "media_player.kitchen"
    for bad in ("light.kitchen", "media_player.Kitchen; rm", "kitchen"):
        with pytest.raises(config.ConfigError):
            config.from_dict({**base, "song_player": bad}, tmp_path)


def test_tile_folders_hold_the_current_birds_song_only(library, tmp_path):
    """0.8.0: a tile opens its fixed folder: current song or nothing."""
    media = tmp_path / "media"
    lib = Library(library.root, media_dir=media)
    folder = media / "songs" / "tiles" / "today-1"
    assert lib.place_tile_song("today-1", "Turdus merula", "Merle noir")
    assert [p.name for p in folder.iterdir()] == ["Merle noir.mp3"]
    assert (folder / "Merle noir.mp3").read_bytes() == b"ID3song"
    # A name cannot escape the folder or hide the file.
    assert lib.place_tile_song("today-1", "Turdus merula", "../../.x/y")
    assert [p.name for p in folder.iterdir()] == ["x y.mp3"]
    # No song for the bird, or no bird: the folder is emptied.
    assert lib.place_tile_song("today-1", "Streptopelia turtur", "Tourterelle")
    assert list(folder.iterdir()) == []
    assert lib.place_tile_song("today-1", "Turdus merula", "Merle noir")
    assert lib.place_tile_song("today-1", None, "")
    assert list(folder.iterdir()) == []
    with pytest.raises(ValueError, match="unknown tile"):
        lib.place_tile_song("../../etc", "Turdus merula", "Merle noir")
    assert sorted(p.name for p in media.iterdir()) == ["songs"]
    # A tile folder that is a link elsewhere is refused, and nothing there is touched.
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.mp3").write_bytes(b"other")
    (media / "songs" / "tiles" / "today-2").symlink_to(elsewhere)
    assert not lib.place_tile_song("today-2", "Turdus merula", "Merle noir")
    assert [p.name for p in elsewhere.iterdir()] == ["keep.mp3"]


def test_gallery_fills_the_tile_folders(library, tmp_path):
    media = tmp_path / "media"
    lib = Library(library.root, media_dir=media)
    gallery = Gallery(Publisher(Recorder()), lib)
    gallery.enrich({"scientific_name": "Turdus merula", "common_name": "Merle noir"})
    gallery.show_last("Turdus merula")
    gallery.show_species(
        [
            {"scientific_name": "Streptopelia turtur", "common_name": "T", "count": 1},
            {"scientific_name": "Turdus merula", "common_name": "Merle", "count": 1},
        ],
        {},
    )
    tiles = media / "songs" / "tiles"
    found = {p.parent.name: p.name for p in tiles.rglob("*.mp3") if p.is_file()}
    assert found == {"last-bird": "Merle noir.mp3", "today-2": "Merle.mp3"}
    assert sorted(p.name for p in tiles.iterdir()) == [
        "last-bird",
        *(f"today-{n}" for n in range(1, 7)),
    ]
    gallery.show_species([], {})
    assert {p.parent.name for p in tiles.rglob("*.mp3")} == {"last-bird"}


def test_dashboard_taps_play_on_this_device_and_long_press_opens_details():
    from urllib.parse import unquote

    import yaml

    root = Path(__file__).resolve().parents[2]
    scripts = yaml.safe_load((root / "docs/home-assistant/scripts.yaml").read_text())
    assert {"mouflon_play_song", "mouflon_play_last_bird", "mouflon_play_today"} <= set(
        scripts
    )
    play = scripts["mouflon_play_song"]
    assert set(play["fields"]) == {"slot", "player"}
    text = json.dumps(play)
    assert "song_player" in text
    assert "media_player.play_media" in text
    assert "REPLACE_ME" not in text
    raw = (root / "docs/home-assistant/birds-dashboard.yaml").read_text()
    assert "browser_mod" not in raw
    dashboard = yaml.safe_load(raw)
    found = {}

    def walk(node):
        if isinstance(node, dict):
            entity = node.get("entity", "")
            if node.get("type") == "picture-entity" and entity.endswith("_drawing"):
                found[entity] = node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(dashboard)
    assert len(found) == 7
    for entity, card in found.items():
        tap = card["tap_action"]
        assert tap["action"] == "navigate"
        assert card["hold_action"]["action"] == "more-info"
        # Home Assistant's own media panel, "this device" player ("browser"),
        # one encoded path segment: type "" (a folder), then the media-source id.
        prefix = "/media-browser/browser/"
        assert tap["navigation_path"].startswith(prefix)
        segment = tap["navigation_path"][len(prefix) :]
        assert "/" not in segment
        tile = (
            "last-bird" if "last_bird" in entity else f"today-{entity.split('_')[-2]}"
        )
        assert unquote(segment) == "," + tile_media_id(tile)

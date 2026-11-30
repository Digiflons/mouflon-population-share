"""Shared confirmation spec (MOUL-63): the Pi passes the same fixtures as the iOS
companion (``ios/Tests/MouflonCoreTests``). Edit ``shared/confirmation/`` and both
sides must still pass."""

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from mouflon_population import config
from mouflon_population import second_opinion as so
from mouflon_population.local_check import (
    MIN_RECORDS,
    MIN_SHARE,
    WEEKS,
    LocalObservations,
)
from mouflon_population.rarity import (
    REQUIRED_STEPS,
    ConfirmationTracker,
    Observation,
    assess,
    confirmation_band,
    garden_level,
    regional_level,
    silent_check_outcome,
)
from mouflon_population.service import birdnet_week

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "shared/confirmation"
FILE = json.loads((SPEC / "thresholds.json").read_text(encoding="utf-8"))
GARDEN_MODEL = FILE["defaults"]["garden"]
START = datetime(2026, 5, 10, 7, 0, tzinfo=UTC)


def limits(model: str) -> dict:
    """The limits for one acoustic model: its score limits plus every shared one."""
    if model not in FILE["models"]:
        raise KeyError(f"unknown acoustic model: {model!r}")
    entry = FILE["models"][model]
    return {**FILE["shared"], **{k: v for k, v in entry.items() if k != "status"}}


THRESHOLDS = limits(GARDEN_MODEL)


def fixture(name: str) -> dict:
    return json.loads((SPEC / "fixtures" / f"{name}.json").read_text(encoding="utf-8"))


def ids(cases: list[dict], key: str = "name") -> list[str]:
    return [str(c.get(key, i)) for i, c in enumerate(cases)]


def per_model(name: str, key: str) -> list[tuple[str, dict]]:
    """Each case once per model in the fixture's 'models', unless it names one."""
    data = fixture(name)
    return [
        (model, case)
        for case in data[key]
        for model in ([case["model"]] if "model" in case else data["models"])
    ]


def model_ids(pairs: list[tuple[str, dict]]) -> list[str]:
    return [f"{model}-{case['name']}" for model, case in pairs]


class TestModels:
    def test_the_garden_uses_the_calibrated_model(self):
        assert GARDEN_MODEL == "birdnet-2.4"
        assert FILE["models"][GARDEN_MODEL]["status"] == "calibrated"

    def test_every_model_has_every_score_limit(self):
        keys = {
            "status",
            "silent_check_min",
            "min_confidence",
            "second_opinion_threshold",
            "rare_min_confidence",
        }
        for entry in FILE["models"].values():
            assert set(entry) == keys
            assert entry["status"] in {"calibrated", "provisional"}

    @pytest.mark.parametrize(
        "case", fixture("models")["cases"], ids=lambda c: c["model"]
    )
    def test_resolution(self, case):
        resolved = limits(case["model"])
        for key, value in case["limits"].items():
            assert resolved[key] == value, key
        status = FILE["models"][case["model"]]["status"]
        assert (status == "provisional") is case["provisional"]

    def test_defaults(self):
        assert fixture("models")["defaults"] == FILE["defaults"]

    @pytest.mark.parametrize("model", fixture("models")["unknown"])
    def test_unknown_model_is_refused(self, model):
        with pytest.raises(KeyError):
            limits(model)


class TestThresholdsMatchThePi:
    def test_app_defaults(self):
        defaults = config.from_dict({})
        assert defaults.silent_check_min == THRESHOLDS["silent_check_min"]
        assert defaults.min_confidence == THRESHOLDS["min_confidence"]
        assert (
            defaults.second_opinion_threshold == THRESHOLDS["second_opinion_threshold"]
        )
        assert defaults.rare_min_confidence == THRESHOLDS["rare_min_confidence"]
        assert defaults.perch_agreement == THRESHOLDS["perch_agreement"]
        assert defaults.rare_confirm_minutes == THRESHOLDS["confirm_window_minutes"]
        assert defaults.common_confirm_twice == THRESHOLDS["common_confirm_twice"]
        assert defaults.rare_garden_days == THRESHOLDS["rare_garden_days"]
        assert defaults.regional_threshold == THRESHOLDS["regional_threshold"]

    def test_code_constants(self):
        assert THRESHOLDS["perch_logit_offset"] == so.LOGIT_OFFSET
        assert THRESHOLDS["perch_agreement"] == so.AGREE_SCORE
        assert THRESHOLDS["local_min_records"] == MIN_RECORDS
        assert THRESHOLDS["local_min_share"] == MIN_SHARE
        assert THRESHOLDS["weeks"] == WEEKS
        assert THRESHOLDS["required_checks"] == REQUIRED_STEPS


@pytest.mark.parametrize(
    "case", fixture("calendar")["cases"], ids=ids(fixture("calendar")["cases"], "date")
)
def test_calendar(case):
    day = datetime.fromisoformat(case["date"])
    assert birdnet_week(day) == case["week"]


@pytest.mark.parametrize(
    "case",
    fixture("perch_score")["cases"],
    ids=ids(fixture("perch_score")["cases"], "logit"),
)
def test_perch_score(case):
    score = so.perch_score(case["logit"], THRESHOLDS["perch_logit_offset"])
    assert math.isclose(score, case["score"], abs_tol=1e-3)
    assert (score >= THRESHOLDS["perch_agreement"]) is case["agree"]


BANDS = per_model("bands", "cases")


@pytest.mark.parametrize(("model", "case"), BANDS, ids=model_ids(BANDS))
def test_band(model, case):
    t = limits(model)
    band = confirmation_band(
        case["confidence"],
        is_rare=case["is_rare"],
        local=case["local"],
        silent_min=t["silent_check_min"],
        min_confidence=t["min_confidence"],
        sure_threshold=t["second_opinion_threshold"],
        confirm_twice=case.get("confirm_twice", t["common_confirm_twice"]),
    )
    assert band == case["band"]


@pytest.mark.parametrize(
    "case", fixture("silent_check")["cases"], ids=ids(fixture("silent_check")["cases"])
)
def test_silent_check(case):
    outcome = silent_check_outcome(
        case["local"], case["perch"], case["score"], THRESHOLDS["perch_agreement"]
    )
    assert outcome == case["outcome"]


def _table(spec: dict) -> LocalObservations:
    def expand(default: int, weeks: dict[str, int]) -> list[int]:
        return [weeks.get(str(w), default) for w in range(1, WEEKS + 1)]

    return LocalObservations(
        {
            "calendar": "birdnet-48",
            "totals": [spec["total_per_week"]] * WEEKS,
            "species": {
                name: expand(s["default"], s["weeks"])
                for name, s in spec["species"].items()
            },
            "aliases": spec["aliases"],
        }
    )


LOCAL = fixture("local_check")
BUNDLED = LocalObservations.load(ROOT / "app/crosscheck")
TABLES = {name: _table(spec) for name, spec in LOCAL["tables"].items()} | {
    "bundled": BUNDLED
}


@pytest.mark.parametrize(
    "case", LOCAL["cases"], ids=[f"{c['species']}-w{c['week']}" for c in LOCAL["cases"]]
)
def test_local_check(case):
    table = TABLES[case["table"]]
    assert table is not None, "app/crosscheck/belgium-weekly.json is missing"
    if "records" in case:
        assert table.share(case["species"], case["week"])[0] == case["records"]
    assert table.level(case["species"], case["week"]) == case["level"]


RARITY = fixture("garden_rarity")


@pytest.mark.parametrize("case", RARITY["garden"])
def test_garden_level(case):
    level = garden_level(
        case["first_ever"], case["distinct_days"], THRESHOLDS["rare_garden_days"]
    )
    assert level == case["level"]


@pytest.mark.parametrize("case", RARITY["regional"])
def test_regional_level(case):
    level = regional_level(case["probability"], THRESHOLDS["regional_threshold"])
    assert level == case["level"]


SCENARIOS = per_model("confirmation", "scenarios")


@pytest.mark.parametrize(("model", "scenario"), SCENARIOS, ids=model_ids(SCENARIOS))
def test_confirmation(model, scenario):
    t = limits(model)
    tracker = ConfirmationTracker(
        t["rare_min_confidence"],
        timedelta(minutes=t["confirm_window_minutes"]),
        local_lookup=lambda _s, _w: scenario["local"],
    )
    mode = {
        "required": scenario.get("required", t["required_checks"]),
        "needs_repeat": scenario.get("needs_repeat", False),
        "perch": scenario.get("perch", "skipped:not_needed"),
    }
    rarity = assess("new", "usual", None)
    entry = None
    for step, event in enumerate(scenario["events"]):
        if "detect" in event:
            seen = Observation(
                START + timedelta(minutes=event["t"]), "Camera 1", event["detect"]
            )
            state, entry = tracker.observe(
                "Species testus", "Test", rarity, seen, **mode
            )
        else:
            state = tracker.record_perch(entry, event["perch"])
        expect = event["expect"]
        where = f"event {step}"
        assert state == expect["state"], where
        assert tracker.done_count(entry) == expect["done"], where
        assert (
            tracker.progress(entry, confirmed=state == "confirmed")
            == expect["progress"]
        ), where
        if "checks" in expect:
            assert tracker.states(entry) == expect["checks"], where

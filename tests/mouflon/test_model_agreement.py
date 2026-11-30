"""BirdNET 3.0 (the iOS companion's model) against the Pi's BirdNET 2.4 (MOUL-63).

The real comparison needs both models: downloaded in CI, skipped locally when they
cannot be fetched. It reports the agreement per species (as a warning in the test
summary) and never fails on a low agreement: calibrating 3.0 is a later step."""

import importlib.util
import json
import os
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "agreement", ROOT / "tools/model_agreement/agreement.py"
)
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


def test_agreement_per_species():
    pi = [(0, "Turdus merula", 0.9), (1, "Turdus merula", 0.6), (5, "Parus major", 0.7)]
    pi += [(9, "Erithacus rubecula", 0.3)]  # below the Pi's limit: not compared
    other = [
        (1, "Turdus merula", 0.4),  # matches windows 0 (neighbour) and 1
        (8, "Parus major", 0.9),  # too far from window 5
        (9, "Erithacus rubecula", 0.8),  # the Pi heard it, weakly: not "only other"
        (12, "Upupa epops", 0.55),
        (13, "Upupa epops", 0.1),
    ]
    report = tool.agreement(pi, other, pi_min=0.5, other_min=0.2)
    assert report["species"] == {
        "Parus major": {"pi_windows": 1, "matched": 0, "agreement": 0.0},
        "Turdus merula": {"pi_windows": 2, "matched": 2, "agreement": 1.0},
    }
    assert report["only_other"] == {"Upupa epops": 1}
    assert report["overall"] == 0.67


def test_labels_become_scientific_names():
    assert tool.scientific("Turdus merula_Eurasian Blackbird") == "Turdus merula"
    assert tool.scientific("Turdus merula") == "Turdus merula"


@pytest.mark.parametrize(
    ("label", "species"),
    [
        ("Junco hyemalis_Dark-eyed Junco", True),
        ("Cardinalis cardinalis", True),
        ("Engine", False),
        ("Engine_Engine", False),
        ("Human vocal_Human vocal", False),
        ("Dog_Dog", False),
    ],
)
def test_only_species_are_compared(label, species):
    assert tool.is_species(label) is species


def test_birdnet_30_against_the_pi_on_the_test_recordings():
    limits = json.loads((ROOT / "shared/confirmation/thresholds.json").read_text())
    try:
        report = tool.compare(limits["models"])
    except Exception as error:
        if os.environ.get("GITHUB_ACTIONS"):
            raise
        pytest.skip(f"BirdNET models not available here: {error}")
    assert report["species"], "the Pi's model found no bird in the test recordings"
    lines = [
        f"{name}: {s['matched']}/{s['pi_windows']} ({s['agreement']:.0%})"
        for name, s in report["species"].items()
    ]
    warnings.warn(
        "BirdNET 3.0 vs Pi (2.4), agreement per species: "
        + "; ".join(lines)
        + f". Overall {report['overall']:.0%}. Heard only by 3.0: "
        + (", ".join(report["only_other"]) or "none"),
        stacklevel=1,
    )

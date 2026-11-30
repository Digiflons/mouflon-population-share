"""Per-species agreement between the garden's model and another BirdNET model.

The iOS companion runs BirdNET 3.0; the Pi runs BirdNET 2.4 (MOUL-63). Before the
companion's limits are calibrated, 3.0 is checked against the Pi's results on the
shared test recordings: for every species the Pi detects at or above its
``min_confidence``, the share of those 3-second windows where the other model hears
the same species at or above the other model's ``silent_check_min`` (in the same
window or a neighbour). Species the other model hears confidently but the Pi never
does are listed too. Text only: the recordings are the repository's test audio,
never garden or walk sound.

Usage: PYTHONPATH=app/src python tools/model_agreement/agreement.py [recording ...]
"""

from __future__ import annotations

import json
import re
import sys
import threading
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECORDINGS = (
    ROOT / "app/example/soundscape-60s.flac",
    ROOT / "tests/data/soundscape/soundscape.wav",
)
FLOOR = 0.1
SPECIES = re.compile(r"^[A-Z][a-z]+ [a-z][a-z-]+$")

Detection = tuple[int, str, float]  # window index, scientific name, confidence


def agreement(
    pi: list[Detection],
    other: list[Detection],
    pi_min: float,
    other_min: float,
    tolerance: int = 1,
) -> dict:
    """Per-species agreement of ``other`` with ``pi`` (see the module docstring)."""
    heard = defaultdict(set)
    for window, name, confidence in other:
        if confidence >= other_min:
            heard[name].add(window)
    pi_windows = defaultdict(set)
    pi_any = set()
    for window, name, confidence in pi:
        pi_any.add(name)
        if confidence >= pi_min:
            pi_windows[name].add(window)
    species, matched_total, total = {}, 0, 0
    for name, windows in sorted(pi_windows.items()):
        matched = sum(
            1
            for w in windows
            if any(w + d in heard[name] for d in range(-tolerance, tolerance + 1))
        )
        species[name] = {
            "pi_windows": len(windows),
            "matched": matched,
            "agreement": round(matched / len(windows), 2),
        }
        matched_total += matched
        total += len(windows)
    only_other = {
        name: len({w for w, n, c in other if n == name and c >= pi_min})
        for name in sorted({n for _, n, c in other if c >= pi_min} - pi_any)
    }
    return {
        "species": species,
        "only_other": only_other,
        "overall": round(matched_total / total, 2) if total else None,
    }


def scientific(label: str) -> str:
    return label.split("_", 1)[0].strip()


def is_species(label: str) -> bool:
    """A binomial ("Genus species"), not a human or non-species sound class. The
    3.0 labels may carry the scientific name only, so the garden's "X_X" test for
    non-species classes cannot be used here."""
    return "human" not in label.lower() and bool(SPECIES.match(scientific(label)))


def detections(predict, recordings) -> list[Detection]:
    """Species detections only (both models have non-species classes, such as
    "Engine", and human sounds)."""
    from mouflon_population.sources import FileSource

    found, offset = [], 0
    for path in recordings:
        count = 0
        for count, window in enumerate(
            FileSource(path.name, path, realtime=False).windows(threading.Event()),
            start=1,
        ):
            index = offset + count - 1
            found += [
                (index, scientific(n), c) for n, c in predict(window) if is_species(n)
            ]
        offset += count + 2  # recordings never neighbour each other
    return found


def predictor(version: str):
    import birdnet
    from mouflon_population import SAMPLE_RATE

    if version == "2.4":
        model = birdnet.load(
            "acoustic", "2.4", "tf", precision="fp16", lang="en_us", library="litert"
        )
    else:
        model = birdnet.load("acoustic", version, "onnx", lang="en_us")
    session = model.predict_session(
        top_k=10,
        n_producers=1,
        n_workers=1,
        batch_size=1,
        default_confidence_threshold=FLOOR,
        show_stats=None,
    )
    session.__enter__()

    def predict(window):
        rows = session.run_arrays([(window, SAMPLE_RATE)]).to_structured_array()
        return [(str(r["species_name"]), float(r["confidence"])) for r in rows]

    return predict, session


def compare(limits: dict, recordings=RECORDINGS, other: str = "3.0") -> dict:
    """Runs both models on the recordings. ``limits`` maps model name to limits."""
    runs = {}
    for version in ("2.4", other):
        predict, session = predictor(version)
        try:
            runs[version] = detections(predict, recordings)
        finally:
            session.__exit__(None, None, None)
    report = agreement(
        runs["2.4"],
        runs[other],
        pi_min=limits["birdnet-2.4"]["min_confidence"],
        other_min=limits[f"birdnet-{other}"]["silent_check_min"],
    )
    report["recordings"] = [str(p.relative_to(ROOT)) for p in recordings]
    return report


def main(argv: list[str]) -> int:
    data = json.loads((ROOT / "shared/confirmation/thresholds.json").read_text())
    recordings = tuple(Path(a).resolve() for a in argv) or RECORDINGS
    print(json.dumps(compare(data["models"], recordings), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

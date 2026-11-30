# Shared confirmation spec (garden App and iOS companion)

Jira: MOUL-63 (built on MOUL-53, MOUL-54, MOUL-55). This folder is the **single description** of how a BirdNET detection becomes a confirmed bird. Two implementations follow it and are tested against the same files:

| Side | Code | Test |
|---|---|---|
| Garden App (Pi, Python) | `app/src/mouflon_population/rarity.py` (`confirmation_band`, `silent_check_outcome`, `ConfirmationTracker`, `garden_level`, `regional_level`), `local_check.py`, `second_opinion.perch_score`, `service.birdnet_week` | `tests/mouflon/test_shared_spec.py` |
| iOS companion (Swift) | `ios/MouflonCore/Sources/MouflonCore/` | `ios/MouflonCore/Tests/MouflonCoreTests/` |

**To change the rule:** change the fixtures (and `thresholds.json` if a limit moves), then make both sides pass. Changing a limit on the Pi also means changing `thresholds.json`: the Python test checks the App's defaults against it.

## Files

- `thresholds.json` (version 2): every limit. `shared` holds the limits that do not depend on the acoustic model (Perch, the 2-of-4 rule, the local check, rarity). `models` holds the four **score limits of each BirdNET model** (`silent_check_min`, `min_confidence`, `second_opinion_threshold`, `rare_min_confidence`) with a `status`: `calibrated` or `provisional`. `defaults` names each side's model: the garden uses `birdnet-2.4`, the companion `birdnet-3.0`. The Pi's App options (`config.py`) default to the `birdnet-2.4` limits; the companion bundles the file.
- `fixtures/models.json`: resolving one model's limits (its score limits plus the shared ones), its status, and refusing an unknown model.
- `fixtures/calendar.json`: BirdNET's 48-week calendar.
- `fixtures/perch_score.json`: Perch's score from its raw output (logit).
- `fixtures/bands.json`: which path a detection takes. Model-aware: each case runs once per model listed in the file's `models`, unless it names its own `model`.
- `fixtures/silent_check.json`: when a silent-band detection is rescued.
- `fixtures/local_check.json`: the Belgian observation check, on small synthetic tables and on the real bundled table `app/crosscheck/belgium-weekly.json`.
- `fixtures/garden_rarity.json`: garden and regional rarity levels.
- `fixtures/confirmation.json`: step-by-step confirmation scenarios, model-aware in the same way.

## Models and calibration

- **Garden: BirdNET 2.4** (FP16 on LiteRT). Its limits are `calibrated`: they are the App options the garden has used since 0.7.0.
- **Companion: BirdNET 3.0** (ONNX, Apache 2.0 with its acceptable-use policy; 32 kHz input, 3-second windows, 11,725 classes of which only bird species are kept). The two models do not give the same score for the same sound, so the companion never claims to match the Pi's 2.4 scores. Its limits are **provisional**: they start at the 2.4 values, clearly marked, until they are calibrated from data.
- **Validation against the Pi:** `tools/model_agreement/agreement.py` runs both models on the shared test recordings (`app/example/soundscape-60s.flac`, `tests/data/soundscape/soundscape.wav`) and reports, per species the Pi detects at its `min_confidence`, the share of those windows where 3.0 hears the same species at its `silent_check_min` (same or neighbouring window), plus the species only 3.0 hears. CI runs it with the Python tests (`tests/mouflon/test_model_agreement.py`) and prints the result; it never fails on a low agreement.
- **Calibration (later sprint):** from the agreement report and the owner's first confirmed walks, the team proposes 3.0 limits, changes `thresholds.json` and the 3.0 fixtures, sets `status` to `calibrated`, and both sides must pass. Until then the app shows that its limits are provisional.
- **No geo model on the phone.** The BirdNET geo models are CC BY-NC-SA (not store-compatible), so the companion's regional level is always `unknown`. "Plausible here this week" comes from the local check (the bundled GBIF weekly statistics).

## The rule

**Calendar.** BirdNET weeks: four per month, `week = (month − 1) × 4 + min(4, ceil(day / 7))`, 1 to 48.

**Perch score.** `score = sigmoid(logit − 8.0)`. Perch **agrees** when the score is at least **0.70** (a logit of about 8.85).

**Local check (Belgian GBIF statistics).** Over the BirdNET week and its two neighbours (week 48 and week 1 are neighbours), the species is **observed** when it has at least **30 records** and at least **0.01 %** of all bird records; otherwise **rare**. Names missing from the table are looked up through its `aliases`. No statistics (or outside Belgium, on the phone) gives **skipped**.

**Bands** (BirdNET score `c`; the four score limits are the model's own, shown here with their current values for both models):

| Score | Band | Path |
|---|---|---|
| `c < 0.20` | `ignored` | dropped |
| `0.20 ≤ c < 0.50` | `silent` | silent check (below) |
| `0.50 ≤ c < 0.75`, or new / rare / unusual / threatened, or local check **rare** | `checks` | provisional, four checks, two needed |
| `c ≥ 0.75`, common, local check not **rare** | `repeat` | provisional, confirmed once heard again |
| same, with "confirm twice" off | `at_once` | confirmed at once |

**Silent check.** Rescued only if the local check is **observed** and Perch's score is at least **0.70**. Local **rare** → rejected; local skipped, Perch off or Perch skipped → skipped; Perch below 0.70 → rejected. A rescued bird becomes provisional with Perch and local already done and needs **three** checks.

**Confirmation: two checks out of four**, within **15 minutes** of the first detection (a detection exactly 15 minutes later still counts; later starts a new entry):

| Check | Done | Failed | Skipped |
|---|---|---|---|
| confident | a detection ≥ 0.75 | — (pending) | — |
| again | two detections | — (pending) | — |
| perch | Perch agrees | Perch disagrees | Perch skipped or not asked |
| local | observed | rare | no statistics |

- Confirmed when done checks ≥ needed (2, or 3 for a rescued bird). A sure common bird (`repeat`) is confirmed only once heard again.
- A Perch disagreement is kept over a later "skipped"; a later agreement replaces it; an agreement is never lost.
- **Progress** (%): 100 once confirmed; 50 for a sure common bird waiting for its repeat; otherwise `round(100 × min(done, needed) / needed)`, rounding half to even.

**Rarity.** Garden: **new** (first ever), **rare** (heard on fewer than 3 distinct days in the last 12 months), else **regular**. Regional: **unknown** without a probability, **unusual** below 0.10, else **usual** (the companion has no geo model: always **unknown**). The companion uses the garden rule on its own walk journal for "Nouveau pour moi" ("New for me"); when a garden is linked in its settings, a species absent from the garden's list is "Nouveau pour le jardin" ("New for the garden").

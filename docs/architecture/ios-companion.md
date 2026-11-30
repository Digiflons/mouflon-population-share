# Architecture decision record — iOS companion app (MOUL-63)

Status: **Sprint 0 closed, architecture approved by the owner on 2026-11-28 (11:28).** Owner: architect. Threat model: [`../security.md`](../security.md) §3. Work file: [`../work/2026-11-28-ios-companion.md`](../work/2026-11-28-ios-companion.md). Jira: epic MOUL-63.

Sprint 0 delivered the shared confirmation logic, its tests, the privacy and language guards, and an empty app shell. Later sprints build on this approved page; a change to it needs the owner's new decision.

## 1. In one paragraph

A native **iPhone app**, for the owner only, installed through **TestFlight** (target: a recent iPhone with plenty of memory). On a walk, the owner taps "Commencer la promenade" ("Start the walk"). The phone listens through its own microphone, **offline**, analyses the sound **in memory, 3 seconds at a time, then drops it: nothing audio is ever kept, logged or synced**, exactly as in the garden. It runs **BirdNET 3.0** (Apache 2.0); uncertain or rare birds go through the **same confirmation rule** as the garden (Perch second opinion, the bundled GBIF weekly statistics for "plausible here this week", two checks out of four), read from the **same shared files**, with score limits **per model**. At the end of the walk, the app writes a page in a vintage **walk journal**: the engravings, bird names in French or English, date, place, a map (online) or the trace drawn on paper (offline), "Nouveau pour moi" ("New for me") and, only if a garden is linked in the settings, "Nouveau pour le jardin" ("New for the garden"). The app works **fully standalone**, without Home Assistant. The journal can be **synced, end-to-end encrypted, to the owner's own Cloudflare** account; the encryption key lives in **iCloud Keychain**. Every bundled part is chosen to stay compatible with a possible **free App Store release** later, while distribution stays owner-only TestFlight. The garden App on the Pi does not change and stays without Cloudflare.

## 2. The big picture

```mermaid
flowchart TB
  subgraph repo["One repository (monorepo)"]
    lib[("app/library<br/>engravings (public domain),<br/>songs (store-compatible only)")]
    cc[("app/crosscheck<br/>GBIF weekly table, Perch aliases")]
    spec[("shared/confirmation<br/>spec, per-model thresholds, fixtures")]
  end
  subgraph pi["Raspberry Pi (unchanged)"]
    garden["Garden App (Python)<br/>BirdNET 2.4, no audio kept,<br/>no Cloudflare"]
  end
  subgraph phone["iPhone (TestFlight, owner only)"]
    mic["Phone microphone<br/>(walk started by the owner)"] --> win["3-second windows<br/>in memory, then dropped"]
    win --> bn["BirdNET 3.0<br/>(ONNX Runtime)"]
    bn --> core["MouflonCore<br/>bands, 2-of-4 rule"]
    core -- "bird in confirmation" --> perch["Perch v2<br/>(ONNX Runtime)"]
    perch --> core
    core --> journal[("Walk journal<br/>species, time, confidence only")]
    gps["Location<br/>(walking accuracy)"] --> journal
    key[("iCloud Keychain<br/>journal key")]
  end
  lib --> garden
  cc --> garden
  spec -. "tested by" .-> garden
  lib -- "copied at build time" --> phone
  cc -- "copied at build time" --> phone
  spec -- "copied at build time,<br/>tested by MouflonCore" --> phone
  journal -- "encrypted on the phone<br/>(AES-GCM)" --> worker["Owner's Cloudflare<br/>Worker + private R2 bucket<br/>(behind Access)"]
  ha["Owner's Home Assistant<br/>(existing remote access)"] -. "optional 'My garden' link:<br/>garden species list, read-only" .-> core
```

## 3. Decisions and the options we compared

### 3.1 Language and interface: Swift + SwiftUI, iOS 17 minimum

- **Swift + SwiftUI** (owner's decision). iOS 17 is the minimum: it brings SwiftData and the Observation framework.
- **Target device (owner's decision, 2026-11-28): a recent iPhone with plenty of memory.** BirdNET 3.0 (about 0.4 GB loaded, to measure in Sprint 1) and Perch v2 (about 0.56 GB, measured on the Pi's runners) fit comfortably together, so Perch rarely has to skip itself for lack of memory.
- **Interface language (owner's decision, 2026-11-28):** the interface is localisable in French and English through an Xcode **String Catalog** (`ios/MouflonCompanion/App/Localizable.xcstrings`), French by default, English available. `Texts.swift` only looks keys up in the catalog; a test checks that every key exists in both languages and that no screen writes text inline. **Bird names** come from the model's label file in the app's language (BirdNET 3.0 ships French and English names). All documentation stays in English.
- The Xcode project is **generated** from `ios/project.yml` with **XcodeGen**, not committed: a text file is easy to review, never conflicts, and CI can rebuild it.
- The pure logic (thresholds, bands, confirmation, local statistics, rarity, the journal entry) is a **Swift package**, `ios/MouflonCore`, with no interface, no audio, no network and no logging. It builds on macOS, iOS **and Linux**, so CI tests it on a cheap Linux runner.

### 3.2 On-device inference

**BirdNET (owner's decision, 2026-11-28): BirdNET 3.0, not 2.4.**

| Option | For | Against |
|---|---|---|
| A. BirdNET 2.4, converted to Core ML | The Pi's model: the same scores | CC BY-NC-SA 4.0: never compatible with a store release; needs a conversion and a parity gate |
| **B. BirdNET 3.0 (ONNX) on ONNX Runtime** | **Apache 2.0** with an acceptable-use policy (store-compatible); newer and broader; the same engine as Perch, so one runtime in the app | Not the Pi's model: scores differ, so limits must be calibrated separately; about 345 MB (FP32), an FP16 copy about half |
| C. BirdNET 3.0 converted to Core ML | Neural Engine, lower battery use | A conversion to prove; a later optimisation only if B's battery use is too high |

**Decision: B.** Facts from the `birdnet` library: 3.0 takes **32 kHz** sound in **3-second windows** and has 11,725 classes (birds, other animals and 16 non-animal sound classes); the companion keeps **bird species only**. The model file is pinned by SHA-256 in `app/models.lock.json` (added in Sprint 1 with the Refresh pins workflow) and checked at build time.

- **No "same scores as the Pi" rule.** Instead:
  1. **Validation against the Pi** on the shared test recordings, **per species**: `tools/model_agreement/agreement.py` runs 2.4 and 3.0 on `app/example/soundscape-60s.flac` and `tests/data/soundscape/soundscape.wav` and reports, for each species the Pi detects at 0.50 or more, the share of those windows where 3.0 hears the same species at its silent-band limit or more (same or neighbouring window), plus the species only 3.0 hears. CI runs it with the Python tests and prints the result in the test summary. In Sprint 1 the same report is produced from the **phone's** 3.0 run (fixture exported from the app) to prove the iOS integration gives the same detections as the Python run of the same file.
  2. **Thresholds per model** in `shared/confirmation/thresholds.json` (version 2): shared limits (Perch, 2-of-4, local check, rarity) plus four score limits per model with a status. The Pi uses `birdnet-2.4` (calibrated, unchanged); the phone uses `birdnet-3.0`. Fixtures are model-aware and pass on both sides.
  3. **Calibration later, from data.** The 3.0 limits start **provisional** at the 2.4 values (marked `"status": "provisional"` in the file and shown as provisional in the app). After the agreement report and the owner's first confirmed walks, the team proposes calibrated values, updates the file and fixtures, and both sides must pass.
- **Names:** 3.0 may use newer scientific names than the library, the GBIF table and Perch's aliases. Sprint 1 adds a reviewed name map so the engraving, the local check and Perch find the right species; until a name is mapped, the local check says "rare", which only adds checks (never a false confirmation).
- **No geo model on the phone (owner's decision).** BirdNET's geo models are CC BY-NC-SA. "Plausible here this week" comes from the bundled **GBIF weekly statistics** (the local check); the regional level is always "unknown" on the phone. Away from the region of the statistics, the local check is "skipped" (it never blocks) and birds are confirmed by the acoustic checks.

**Perch v2**

| Option | For | Against |
|---|---|---|
| **A. The Pi's exact ONNX file on ONNX Runtime** (Microsoft's official Swift package, MIT; Core ML acceleration available inside it) | Same file, same pin, same calibration (`sigmoid(logit − 8)`, agreement 0.70); Apache 2.0 | About 380 MB in the app; about 0.56 GB of memory once loaded |
| B. Convert Perch to Core ML | Possibly faster | Large model with 14,795 classes: conversion risk, and a different file would need its own calibration |
| C. An FP16 copy (half the size) | Smaller | Only if its scores stay within 0.02 of the Pi's file; a later optimisation |

**Decision: A.** As on the Pi, Perch runs **only for birds in confirmation** and for the silent check, one run at a time, loaded when a walk starts and released when it ends or when iOS asks for memory. A skipped Perch never blocks. Perch's limits are shared with the Pi: the same file gives the same scores.

**App size:** about 345 MB (BirdNET 3.0 FP32; the FP16 file is about half, used only if it passes the agreement check) + 380 MB (Perch) + the full bird library. TestFlight accepts apps up to 4 GB: fine.

### 3.3 Listening for a whole walk: nothing audio is ever kept

- **Owner's decision (2026-11-28): recordings are never kept after analysis.** The phone's microphone is analysed in memory, 3 seconds at a time, then dropped, exactly as in the garden. Nothing audio is written to disk, logged, put in the journal, backed up or synced, and there is **no clip switch**. Changing this needs a new owner decision and a security review.
- The owner starts and stops each walk explicitly ("Commencer la promenade" / "Terminer": "Start the walk" / "Finish"). Nothing listens outside a walk.
- **Audio:** `AVAudioEngine` reads the microphone into a 3-second buffer that exists only for one analysis (resampled to 32 kHz for BirdNET 3.0, and as Perch needs); the buffer is a local value passed to the models as a function argument, never stored in a property, file, database or message. The app declares iOS's **background audio** mode so it keeps listening with the screen locked; iOS shows its microphone indicator the whole time. Phone calls and other interruptions pause the walk and resume it after.
- **Guards, as on the Pi:** a Python test on every push (`tests/mouflon/test_ios_guards.py`) fails if any Swift file uses an API that writes or keeps sound (audio recorder, audio file, asset writer, and similar), names an audio file, or if the shared logic imports audio, network, interface or logging frameworks; the app may not expose its files (no file sharing) or add a third-party package outside an allow-list (no analytics or crash SDK). In `MouflonCore`, the journal entry type (`Sighting`) has only species, time, confidence, state and model, and a Swift test fails if a field is added or could hold sound (mirroring the bird log's allowed columns).
- **Location:** `CLLocationManager` with "While using the app" permission and background updates during a walk only; accuracy "nearest ten metres", one point every 30 seconds or 25 metres.
- **Automatic stop:** after 4 hours (an app setting), when the battery falls below 20 %, or when the phone has not moved for 30 minutes.
- **Battery target:** below 10 % per hour; measured in the walk sprint.

### 3.4 Maps: online map, paper trace offline (no offline maps)

- **Owner's decision (2026-11-28): no offline maps.** No map tiles are bundled or cached by the app.
  - **Online:** when there is network (at the end of the walk, or later), `MKMapSnapshotter` draws the walk on an Apple map, which the app turns sepia and frames like an engraving; the image is stored in the journal.
  - **Offline:** the page draws the walk's **trace on paper**, with a compass rose and a scale, without any map, until a map can be made.
  - **Home-privacy masking (kept):** the first and last 200 m of every walk are cut from every map image, every drawn trace and every synced track (threat C2), because walks often start at home.
- **Place name:** reverse geocoding (Apple) when online, stored as a locality name ("près de …", "near …"); offline, filled in later.

### 3.5 Storage on the phone: SwiftData

| Option | For | Against |
|---|---|---|
| **SwiftData** | Apple's own, no dependency, works with SwiftUI | Younger; migrations need care |
| SQLite with GRDB | Mature, explicit SQL | A third-party library |

**Decision: SwiftData**, with a versioned schema: `Walk` (start, end, masked track, place, map image), `Sighting` (the fields of `MouflonCore.Sighting`: species, time, confidence, confirmation state, model), `FirstSeen` (species, first date in the journal). No audio field exists anywhere. Files use iOS's **complete file protection** (unreadable while the phone is locked); the database is excluded from iCloud backups (the encrypted Cloudflare sync is the backup).

### 3.6 "My garden": an optional setting

- **Owner's decision (2026-11-28): the app works fully standalone, with no Home Assistant.** Without a garden link, a page shows only "Nouveau pour moi" ("New for me", first time in the journal).
- **With a garden linked** in the settings ("Mon jardin" / "My garden"), the app reads the **garden species list** from Home Assistant through the owner's **existing remote access**, read-only, and shows "Nouveau pour le jardin" ("New for the garden") for species the garden has never heard. The phone only ever sends `GET` requests for that one list; it never writes to Home Assistant and never reads anything else.
- **Token:** a Home Assistant long-lived access token that the owner creates for a **dedicated, non-administrator** Home Assistant user and pastes into the app. It is stored in the **Keychain, on this device only** (not synced), never logged, never sent to Cloudflare, and revocable at any time from Home Assistant (deleting the token or the user). Home Assistant cannot limit a token to one entity, so the dedicated user and the app's read-only code are the scope (threat C11).
- **Garden side (later story, its own security review):** the garden App publishes the list of species ever heard, with their first date (text only, no audio, no location) as one Home Assistant entity. The phone caches the list (names and dates) and refreshes it when online.

### 3.7 Journal sync to the owner's Cloudflare

- **One Worker + one private R2 bucket, behind Cloudflare Access** (owner's decision). No D1: the index of walks is itself an encrypted object. Only the encrypted journal goes there.
- **End-to-end encryption:** the phone encrypts each walk page (its data and map image) with **AES-GCM 256** (CryptoKit) before sending it. Cloudflare only ever stores unreadable blobs with random names.
- **Key in iCloud Keychain (owner's decision, 2026-11-28):** the key is created on the phone and stored as a **synchronisable** Keychain item, so it follows the owner to a new iPhone through iCloud Keychain, which Apple protects end-to-end. **Recovery implication:** if the owner loses access to his Apple Account (and with it iCloud Keychain), the synced journal **cannot be decrypted** by anyone, including the team; the pages still on the phone remain readable. The owner's guide asks him to keep his Apple Account recovery current (trusted phone number, a recovery contact or recovery key).
- **Authentication:** a **Cloudflare Access service token** (client id and client secret) checked at Cloudflare's edge before the Worker runs; the Worker checks it again. The owner pastes the secret into the app (Keychain, this device only) and into GitHub secrets; never into Git.
- **No telemetry:** Worker logs and analytics off, no third-party SDK in the app.
- **Code:** a small TypeScript Worker (Hono, the team's standard) in `ios/sync-worker/`, deployed by a manual workflow with a Cloudflare API token limited to Workers and R2 on the owner's account. Built in the sync sprint.

### 3.8 Data and spec shared with the Pi (monorepo)

```
app/                    the garden App, unchanged; the single source of the shared data
  library/              engravings, catalogue (songs when present)
  crosscheck/           belgium-weekly.json, perch-aliases.json, manifest.json
  models.lock.json      model fingerprints (the phone checks the same file; 3.0 added in Sprint 1)
shared/confirmation/    spec.md, thresholds.json (per model), fixtures/*.json
tools/model_agreement/  BirdNET 3.0 vs the Pi's 2.4, per species, on the test recordings
ios/
  MouflonCore/          Swift package: the shared logic + tests on the same fixtures
  MouflonCompanion/     SwiftUI app (String Catalog: French default, English)
  project.yml           XcodeGen spec
  scripts/sync-shared-data.sh   copies the shared data into the app before a build
  scripts/store_licences.py     keeps only store-compatible songs in that copy
  sync-worker/          (sync sprint) Cloudflare Worker
```

- The data stays **in `app/`** because the Pi's image is built from that folder.
- `ios/scripts/sync-shared-data.sh` copies `thresholds.json`, `app/crosscheck/`, the library and the OFL fonts into the app's resources (not committed), then removes songs whose licence is not store-compatible from **that copy** (the garden's library is untouched). For a real build it takes the **full library** built by the "Bird illustrations" workflow.
- **The shared spec is tested on both sides:** `tests/mouflon/test_shared_spec.py` runs every fixture through the Pi's real code (with the 2.4 and 3.0 limits) and checks the App's defaults equal the `birdnet-2.4` limits; `ios/MouflonCore/Tests` runs the same fixtures through the Swift code.

### 3.9 CI

- macOS runners cost about ten times a Linux runner. Workflow **"iOS companion"** (`.github/workflows/ios.yml`):
  - **Shared logic** (Linux): `swift test` on `ios/MouflonCore`. On demand, and on pull requests that touch `ios/`, `shared/` or `app/crosscheck/`.
  - **App build** (macOS): on demand only; generates the project and builds it for the simulator, unsigned.
  - **TestFlight upload** (macOS, later): on demand only, in a GitHub environment that needs the owner's approval.
- The Python CI (every push) runs the Pi's side of the shared spec, the iOS source guards, the store-licence filter tests and the 3.0 agreement report.

### 3.10 Licences: everything compatible with a possible free App Store release

Owner's goal (2026-11-28): every bundled part must allow a **free App Store release** later. Distribution stays **owner-only TestFlight** for now; a real release still needs a final licence review (AGENTS.md rule 7). Audit of 2026-11-28:

| Part | Licence | Store-compatible? | Notes |
|---|---|---|---|
| BirdNET 3.0 acoustic model | Apache 2.0 + acceptable-use policy | **Yes** | Keep the notice and follow the policy; attribution in "À propos" ("About") |
| BirdNET 2.4 acoustic and geo models, geo 3.0 | CC BY-NC-SA 4.0 | **No** | **Not bundled** in the companion (garden only) |
| Perch v2 | Apache 2.0 | **Yes** | Keep the notice |
| ONNX Runtime | MIT | **Yes** | Keep the notice |
| Engravings (bird library) | Public domain (Wikimedia Commons scans; 163 of 163 plates in the current full build) | **Yes** | Credits shown as on the Pi; a test checks every plate's credit says public domain |
| Reference songs (xeno-canto) | Per recording: CC BY, BY-SA, BY-NC, BY-NC-SA (BY-ND already excluded by the library build) | **CC0, CC BY, CC BY-SA: yes. NC and ND: flagged, not bundled** | `store_licences.py` removes NC, ND and unknown-licence songs from the companion's copy and lists them. The current full build has **no songs yet**, so nothing is removed today. CC BY-SA songs are adapted (trimmed, normalised), so the adapted clip stays CC BY-SA, credited |
| GBIF weekly statistics | Built only from CC0 and CC BY 4.0 records | **Yes** | Citation from `manifest.json` in "À propos" |
| OFL fonts (IM Fell English, Pinyon Script) | SIL Open Font License 1.1 | **Yes** | Licence files bundled; fonts not sold on their own |

## 4. Sprint plan (after approval)

| Sprint | Content | Needs |
|---|---|---|
| 1 | Model spike: BirdNET 3.0 and Perch on ONNX Runtime on a real iPhone; the phone's agreement report against the Pi on the test recordings; name map 3.0 → library; sizes, speed, memory; 3.0 pinned in `app/models.lock.json` | A Mac with Xcode, or the macOS workflow |
| 2 | A walk: listening in the background (nothing kept), location, confirmation, provisional birds on screen | — |
| 3 | The journal: pages, engravings, online map and paper trace, "New for me", season's new species (with the designer); optional "My garden" link and the garden-side species list | Garden story reviewed |
| 4 | Sync: Worker + R2 + Access, end-to-end encryption, key in iCloud Keychain, restore | Owner's Cloudflare account |
| 5 | Signing and TestFlight upload; calibrated 3.0 limits from the first walks | Owner's Apple Developer account and secrets |

## 5. Owner's decisions (2026-11-28)

All Sprint 0 questions are answered:

1. **Recordings:** never kept after analysis; no clip switch.
2. **Model:** BirdNET 3.0 on the phone, validated per species against the Pi, limits per model, provisional until calibrated; no geo model.
3. **Licences:** every part compatible with a possible free App Store release; TestFlight owner-only for now.
4. **"My garden":** optional; standalone by default; read-only Home Assistant token in the Keychain when linked.
5. **Maps:** online map when there is network, paper trace offline; no offline maps; home-privacy masking kept.
6. **Journal key:** iCloud Keychain (synchronisable); Apple Account recovery must stay current.
7. **Target device:** a recent iPhone with plenty of memory.
8. **Language:** interface and bird names in French (default) and English, String Catalog.
9. **Cloudflare:** Worker + private R2 bucket behind Access, encrypted journal only; the owner pastes the tokens.

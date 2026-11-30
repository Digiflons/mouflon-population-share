# iOS companion (MOUL-63)

Owner-only iPhone app for walks (TestFlight; target: a recent iPhone with 8 GB of memory): recognises birds offline with BirdNET 3.0 and the garden App's confirmation rule (limits per model), and keeps a vintage walk journal. The phone's microphone is analysed in memory, 3 seconds at a time, and **nothing audio is ever kept**. Works fully standalone; "My garden" (Home Assistant, read-only) is optional. **Sprint 0 closed, architecture approved 2026-11-28.**

- Architecture: [`../docs/architecture/ios-companion.md`](../docs/architecture/ios-companion.md)
- Threat model: [`../docs/security.md`](../docs/security.md) §3
- Owner's set-up (Apple, TestFlight, Cloudflare): [`../docs/install-ios.md`](../docs/install-ios.md)
- Shared confirmation spec: [`../shared/confirmation/spec.md`](../shared/confirmation/spec.md)

| Folder | What |
|---|---|
| `MouflonCore/` | Swift package, pure logic (per-model thresholds, bands, 2-of-4 confirmation, GBIF weekly statistics, rarity, the journal entry `Sighting`). No audio, network, UI or logs. Tests read `shared/confirmation/fixtures` and `app/crosscheck` from the repository; `NoAudioTests` keep the journal entry free of sound |
| `MouflonCompanion/App/` | SwiftUI app; texts in the String Catalog `Localizable.xcstrings` (French default, English), looked up through `Texts.swift`, never inline |
| `project.yml` | XcodeGen spec (the Xcode project is generated, not committed) |
| `Config/` | Build settings; your bundle id and team id go in `Local.xcconfig` (ignored by Git) |
| `scripts/sync-shared-data.sh` | Copies the shared data and fonts into the app before a build |
| `scripts/store_licences.py` | Run by the sync script: removes songs under NC, ND or unknown licences from the app's copy (store-compatible parts only) |

Guards outside this folder: `tests/mouflon/test_ios_guards.py` (no API that keeps sound, no third-party SDK, complete French/English catalog) and `tests/mouflon/test_ios_store_licences.py` run with the Python tests on every push; `tools/model_agreement/` compares BirdNET 3.0 with the Pi's model per species.

```
swift test --package-path ios/MouflonCore      # shared logic (macOS or Linux)
cd ios && ./scripts/sync-shared-data.sh && xcodegen generate   # then open the project in Xcode
```

# Security — Mouflon Population

Owner: security-engineer. Last review: 2026-11-21 (sprint "takeover + architecture"), threat model updated the same day with the owner's answers (battery cameras via camera hub, Mosquitto, no audio kept).
How to report a problem: see [`../SECURITY.md`](../SECURITY.md).

This page has four parts: the **threat model** of the proposed design ([architecture](architecture/README.md)), the **security review of the imported BirdNET-Analyzer code**, the **threat model of the iOS companion app** (§3, MOUL-63), and the **threat model and review of the screen Pi** (§4, MOUL-58). Risks are ranked Critical / High / Medium / Low. Anything High or Critical must be closed before the related part ships.

## 1. Threat model of the proposed design

### Firm rule: no audio is kept

The owner decided on 2026-11-21 that **no sound is ever kept**. Sound exists only in memory, 3 seconds at a time. It is never written to disk, logs, history, backups or messages, and never sent anywhere. The only stored data is the **detection log**: species, confidence, source and time. Any change to this rule needs a new decision by the owner and a new security review. Reviews treat any code path that writes or sends audio as a **Critical** finding.

### What we protect

| Asset | Why it matters | Sensitivity |
|---|---|---|
| Sound from the house cameras | Can contain conversations, voices of family and visitors, neighbours, street | **Very high** |
| Camera / camera hub addresses and passwords | The Hub's RTSP address carries a login that opens video and sound of both cameras | **Very high** |
| Camera battery (availability) | A drained battery camera stops recording security video too | Medium |
| Access to Home Assistant (MQTT login, tokens) | Home Assistant controls the house (locks, alarm, lights…) | **High** |
| Detection log (species, confidence, source, time) | Times of bird activity; weakly reveals routines | Low |
| The Raspberry Pi | Runs Home Assistant | High |

### Where the boundaries are

```mermaid
flowchart LR
  subgraph Internet["Internet (untrusted)"]
    models["Model downloads<br/>zenodo.org, tuc.cloud, github.com<br/>(only when the image is built)"]
    gh["GitHub (code, CI)"]
  end
  subgraph LAN["Home network (trusted, but not everyone on it)"]
    cams["2 battery camera<br/>(battery, outdoor)"]
    hub["camera hub<br/>RTSP + login"]
    subgraph Pi["Raspberry Pi"]
      ha["Home Assistant<br/>+ camera & weather integrations"]
      mqtt["MQTT broker<br/>(user + password)"]
      subgraph App["Mouflon App container (non-root, no open port)"]
        audio["Sound in memory only"]
        det["Detections (text)"]
      end
    end
    screen["Dedicated screen<br/>(HA login)"]
  end
  cams -- "wireless" --> hub -- "RTSP, view-only user,<br/>local network only" --> audio --> det
  det -- "text only" --> mqtt --> ha --> screen
  ha -. "battery, wind, rain (read only)" .-> App
  models -. "build time only, checksum verified" .-> App
  audio -. "NEVER" .-x Internet
```

### Threats and what the design does about them

| # | Threat | Rank (if not mitigated) | Mitigation built into the design |
|---|---|---|---|
| T1 | Household sound leaves the house (cloud service, telemetry, bug) | Critical | All analysis on the Pi. No Cloudflare or other new cloud service (owner, 2026-11-21). Remote viewing only through the owner's existing Home Assistant Cloud, behind the owner's Home Assistant login, which can show detections but never sound (none exists); the App needs no internet at runtime (models baked into the image at build time); no cloud component (see architecture §3.8); a test checks the App works with the network cut |
| T2 | Sound is stored and later leaked (disk, backup, logs) | High | **Firm rule: no audio kept** (above). Sound is only in memory, 3 s at a time. Only the detection log is stored, so Home Assistant backups contain no sound. There are no bird clips. A test checks that no audio file is ever created |
| T3 | Conversations indoors are analysed | High | No indoor cameras in Home Assistant today (checked 2026-11-21); indoor sources excluded by default; each camera must be turned on explicitly in the App settings; human-sound classes from BirdNET are discarded inside the App, never published or stored |
| T4 | Camera / camera hub passwords leak (repo, logs, error messages, work files) | High | **As built:** the App reads the hub's RTSP stream directly (Home Assistant's built-in go2rtc cannot be used by an App), with a **separate view-only Hub user** the owner creates. He types its password into the App's settings themselves, as a masked password field stored by Home Assistant. The settings refuse a login written inside the URL. Every log line passes through a masker that removes URL logins and every registered password, including ffmpeg's error messages. Nothing is in Git (`.gitignore` covers `.env`, `secrets.yaml`, keys). Residual risk: the password is visible to processes inside the App's own container (ffmpeg command line), see finding P1 |
| T5 | Someone on the network reaches the App | High | No port opened on the Pi; the Detections page is reached only through Home Assistant Ingress (Home Assistant login required); page is read-only; the upstream desktop interface (finding H1) is not in the App |
| T6 | The App is used to control Home Assistant | High | **As built:** the MQTT login comes from the Supervisor (the Mosquitto App's per-App user), so no MQTT password is typed or stored by the owner for this App. Home Assistant access is the Supervisor token, used only for reading states, the home location and the MQTT details; the code has no service call. The App publishes only under `homeassistant/…/mouflon_population/…` and `mouflon/…` |
| T7 | Poisoned model or dependency (supply chain) | High | Models verified by checksum at build (finding M1); base images pinned by digest (M2); actions pinned by commit (done); Dependabot + Aikido + `pip-audit` in CI (done) |
| T8 | A malformed stream crashes or exploits the audio decoder (ffmpeg) | Medium | Streams only from the local network; ffmpeg kept up to date via image rebuilds; container runs as non-root with a read-only filesystem where possible |
| T9 | The App eats the Pi's CPU/RAM and Home Assistant becomes slow | Medium | Budgets in the architecture (≤ 1 GB RAM, ≤ 1 core); the App skips windows when it falls behind instead of queueing; Supervisor watchdog restarts it |
| T10 | Detection history reveals routines | Low | Stays local; retention limit (proposal: 12 months); no export by default |
| T11 | Sound from a public street or a neighbour's garden | Medium (legal/ethical) | Prefer cameras/microphones aimed at the owner's own garden (check what the "Camera 1" camera hears); this is a private household use. Not legal advice: if a camera faces the street, check Belgian camera and privacy rules before enabling its sound |
| T12 | **Battery drain** from waking the battery cameras for listening; a flat camera also stops its security recording (availability) | Medium | Listening from sunrise to sunset (owner's decision 2026-11-21, MOUL-39) instead of 24/7; unknown sun position = no listening. **Battery stop threshold** per camera (proposal: stop at 40 %, resume at 60 %, also stop if it drops more than 15 points a day), with an alert in Home Assistant. Wind and rain pause (weather station). Battery tracked during the proof of concept, and the source is swapped (dedicated microphone or mains camera) if the drain is too heavy. Fails safe: if the battery level cannot be read, the App does not listen |
| T13 | False or stale sensor values (weather cloud delay, battery not reported) let the guards make wrong decisions | Low | Guards treat missing or stale values (older than about 1 hour) as "do not listen" for the battery and "allowed" for the weather; the decision is logged in the camera status entity |

## 2. Security review of the imported code (BirdNET-Analyzer, upstream `897c6376`)

### What was run

| Check | Tool | Result |
|---|---|---|
| Dependency vulnerabilities (core + dev) | `pip-audit` 2.10.1 | No known vulnerabilities |
| Dependency vulnerabilities (all CI extras: embeddings, train, GUI tests) | `pip-audit` 2.10.1 | **42 known vulnerabilities in Pillow 12.3.0**, pulled in by the pinned `gradio==6.30.0` (see H2). **After the fix: no known vulnerabilities** |
| Secrets in the code | `detect-secrets` | 1 hit, false positive (a folder path in `tests/test_model_directory.py`). No real secret found |
| Static code scan | `bandit` | 2 "High" (SHA-1, false positive in context, fixed — L1), 5 Low |
| Risky patterns | manual search (`shell=True`, `eval`, `pickle`, `verify=False`, plain `http://`) | None found in `birdnet_analyzer/` |
| GitHub Actions | manual review | See M3, M4 (fixed) |
| Dockerfile | manual review | See M2 |
| Model downloads | reading the `birdnet` library 1.5.1 | See M1 |

### Findings

| ID | Rank | Finding | Status |
|---|---|---|---|
| H1 | **High** | The upstream desktop interface (Gradio) is started with `allowed_paths=["/"]` (whole disk on Windows): anyone who can reach its web server can download any file of the machine. | **Closed for the Pi (MOUL-14):** the App image contains no desktop interface. CI fails the build if `gradio`, `webview`, `tensorflow` or `birdnet_analyzer` can be imported in the image. The upstream GUI code still exists in the repository for desktop use (cleanup epic MOUL-10). |
| H2 | **High** | `gradio==6.30.0` (GUI and GUI-test extras) forces **Pillow 12.3.0**, which has 42 published vulnerabilities (memory corruption in image decoders, fixed in Pillow 13.0.0). | **Fixed**: gradio bumped to 6.32.0 (allows Pillow 13) and `pillow>=13.0.0` required in both extras. |
| M1 | Medium | BirdNET **2.4** model files (zenodo.org zips) are downloaded **without a checksum check** in the `birdnet` library. | **Closed (MOUL-16):** the image build checks all 56 model files against `app/models.lock.json` and fails on any difference. The fingerprints were recorded from a download on GitHub's servers on 2026-11-21 (trust on first use, see P3). |
| M2 | Medium | Dockerfile: base images by tag, not by digest; runs as **root**; installs the full TensorFlow | **Closed for the App image (MOUL-15):** base image pinned by digest, Python packages hash-checked, the program runs as an unprivileged user with no capabilities (checked in CI), no TensorFlow. The upstream `Dockerfile` at the repository root is no longer built by CI and is not shipped; it goes with the cleanup epic (MOUL-10). |
| M3 | Medium | Upstream release workflows would publish under the BirdNET team's names: PyPI (OIDC `id-token: write`), Windows Package Manager (token), Linux packages, docs to GitHub Pages (`contents: write`), image to GHCR (`packages: write`) | **Fixed**: those workflows removed; the Docker workflow only builds and tests (no publishing). |
| M4 | Medium | Workflows used actions by moving tags (`@v7`), no explicit token permissions on test/lint, checkout kept the Git token on disk | **Fixed**: every action pinned to a full commit SHA, `permissions: contents: read`, `persist-credentials: false`, Dependabot for actions. |
| M5 | Medium | No lock file: installs are not reproducible | **Closed for the App (MOUL-17):** `app/requirements.lock` with hashes for every package; `pip-audit` checks it in CI. |
| L1 | Low | SHA-1 used for cache keys in `analyze/resume.py` (bandit reports it as High; it is not a security use) | **Fixed**: marked `usedforsecurity=False`. |
| L2 | Low | `settings.py` calls `osascript` (macOS pop-up) via subprocess with an argument list, quotes escaped | Accepted (desktop only, not in the App). |
| L3 | Low | Two `assert` statements in runtime code (`model_utils.py`, `gui/utils.py`) are skipped in optimised Python | Accepted for now; replace when touching those files. |
| L4 | Low | No `SECURITY.md`; `.gitignore` did not cover `.env` / keys / local captures | **Fixed**. |
| L5 | Low | Test-data submodule was missing from the import (registered in `.gitmodules` but not in the tree) — tests could not run, so regressions would go unnoticed | **Fixed**: submodule registered at upstream's pinned commit `0545aad`. |
| P1 | Low | The hub password is passed to ffmpeg on its command line, so it is visible to processes inside the App's own container. | Accepted: the container runs only this App, as an unprivileged user; nothing else can see inside it. |
| P2 | Low | `run.sh` makes `/data/options.json` readable by the App's group so the unprivileged process can read its settings. | Accepted: `/data` is private to this App. |
| P3 | Low | Model fingerprints are trust-on-first-use (recorded from one download on GitHub's servers). | Accepted for the proof of concept; cross-check against the checksums Zenodo publishes when the models are next updated. |
| P4 | Low | `ffmpeg` comes from Debian's package repository without a version pin. | Accepted: Debian stable security updates are wanted; Dependabot rebuild proposals keep the base image current. |
| P6 | Medium | The App maps Home Assistant's media folder read-write (reference songs, MOUL-48). | **Accepted with mitigations:** writes only its own songs folder and reads only its own song files there (since 0.8.0, to skip unchanged ones); since 0.8.0 it also replaces the single `.mp3` in each of its seven fixed tile folders (`songs/tiles/…`, names allow-listed, file names reduced to letters, digits, spaces, apostrophes and hyphens, links refused); covered by unit tests; since 0.8.1 the start script, still as root, creates and owns only `/media/mouflon_population` (never follows a link there, never touches the rest of /media) before dropping privileges, guarded by `tests/mouflon/test_run_script.py`; any change touching /media needs a security review. |
| P5 | Info | The App repository is **private**, so Home Assistant needs credentials to read it. | **Closed as decided (owner, 2026-11-21):** the repository stays private. Home Assistant reads it with a **fine-grained token the owner creates and pastes themselves**: only this repository, *Contents: read-only*, with an expiry. The token sits in the repository address stored by Home Assistant. It never appears in the repository, the work files or chats; the docs only show the `<TOKEN>` placeholder. If it leaks, someone can read the code (no secrets in it) until it expires or is deleted. |

**Aikido:** Aikido is connected to the GitHub repository; this review applied the same categories (dependencies, secrets, workflows, container). Any Aikido finding not listed here will be triaged in the next sprint; false positives are recorded in this page with the reason.

### Security review of the proof-of-concept build (2026-11-21)

Reviewed: every new file under `app/` and `tests/mouflon/`, `tests/e2e/`, and the workflows.
- **Firm no-audio rule:** sound only exists as an in-memory array inside one function call. There is no file write, no sound in logs, MQTT or the bird log. A test checks that the bird-log table has only the allowed columns, and the end-to-end test checks that the App writes no file other than the bird log.
- **Injection:** SQL uses parameters only. ffmpeg is started with an argument list, never through a shell. The preview page escapes every value.
- **Network:** no listening port. Outbound connections go only to the Supervisor, the MQTT broker and the configured RTSP sources.
- **Dependencies:** `pip-audit` on `app/requirements.lock` found no known vulnerabilities. No TensorFlow, Gradio or pywebview.
- **Secrets scan:** no secrets in the new files. The only password-like strings are throw-away values in tests and the end-to-end script.

**No Critical or High finding is open.** H1, M1, M2 (for the App) and M5 are closed. P1 to P4 are accepted Lows. P5 is closed as decided (private repository, read-only token).

**Review of 0.8.0 (reference songs from xeno-canto API v3 and tap to listen, MOUL-48), 2026-11-28:**
- **New outbound host, GitHub Actions only:** `xeno-canto.org` (API v3 searches and the recordings' download links), from the "Bird illustrations" workflow's `songs` and `all` jobs. The Pi still fetches nothing: the clips are bundled in the App image. No new host, port or permission on the Pi.
- **The key (`XENO_CANTO_API_KEY`, pasted by the owner on 2026-11-28 as a repository secret).** xeno-canto v3 takes it only as a URL parameter, so the URL is treated as secret: it is built in one function and never printed; progress lines show only species names, counts and licence labels; errors are reduced to their type and HTTP status (`songs.safe_reason`), never the URL or headers; GitHub also masks the secret in logs. The key goes only to `xeno-canto.org` over HTTPS. Without the key the step is skipped and nothing is requested. Tests check that the key never appears in the step's output, report or manifest.
- **Workflow permissions:** the `songs` job is read-only (`contents: read`). Only `save-songs` has `contents: write`; it runs no project code, downloads the reviewed artifact and commits it to the fixed branch `library-build` (`songs/` folder only), never force-pushes. All actions are pinned to commit SHAs. The `songs` job gets no Wikimedia contact.
- **Rate and terms:** at most four searches per species name (a second name only where xeno-canto files the species under another genus), a pause between requests that grows after any busy answer, retries with backoff honouring Retry-After, and a hard stop before the job's limit. Used for a personal, non-commercial project with each recordist credited.
- **Third-party files:** downloads capped at 60 MB, decoded only by ffmpeg on the throw-away GitHub runner, re-encoded to a plain 48 kbit/s mono MP3 with metadata stripped; the original is deleted at once. The clips are reviewed on `library-build/songs/` before `install.py --songs` copies them in. `install.py` accepts only file names made of lowercase letters, digits and underscores ending in `.mp3`.
- **Licences (rule 7):** CC0, CC BY, CC BY-SA preferred; CC BY-NC and BY-NC-SA only for the garden App (personal, non-commercial); ND and unknown licences refused by the pipeline and again by `install.py`. Recordist, XC number, licence and link kept per clip. The iOS companion and any shareable copy of the library keep only CC0/BY/BY-SA songs (`ios/scripts/store_licences.py`).
- **No garden audio (rule 3):** the songs are third-party reference recordings of each species, prepared on GitHub with no access to the cameras. On the Pi nothing changes for camera sound; the only audio the App writes is still the bundled library songs, into `/media/mouflon_population/songs/`.
- **Tap to listen:** the App does not play anything and gets no new Home Assistant permission. The new `song_player` option is validated as `media_player.<id>` (lowercase letters, digits, underscores) or empty, and only published as an attribute. The Home Assistant script calls only `media_player.play_media` with a media-source id from the App's own sensors, on that player or one chosen in the script's field.
- **Update (2026-11-28, owner's decision: the song plays on the device showing the dashboard).** Three ways were weighed:
  - (a) **Home Assistant's own media page with the "this device" player — chosen.** The tap only navigates inside the Home Assistant frontend. The song is resolved over the user's signed-in connection and played from a short-lived signed link; `/media` stays behind Home Assistant's sign-in (local or Home Assistant Cloud) and nothing is made public. No new dependency, no new permission, no new network path on the Pi. Anyone who can open the dashboard could already open the media page; that is unchanged.
  - (b) **browser_mod (HACS) — refused.** A third-party component that registers every browser showing Home Assistant and lets automations open pop-ups, run actions and play media on them: a large new trust surface for one feature.
  - (c) **Our own HTML5 audio card — deferred.** It would need a JavaScript file served from `/local/`, which Home Assistant serves to anyone without sign-in (the file would hold no secret, but it is a public file and a frontend resource to maintain), and some mobile browsers may block playback after the asynchronous lookup. Possible later, with a device test and the owner's yes.
  - **New writes in the media folder:** seven fixed folders `songs/tiles/last-bird`, `today-1` … `today-6`, each holding at most one `.mp3`, a byte copy of a bundled library song. Tile names are an allow-list; the file name is the bird's name reduced to letters, digits, spaces, apostrophes and hyphens (no path, no hidden file); the App removes only `.mp3` files directly in those seven folders and refuses a folder that resolves elsewhere (a link). Unit tests cover each case. Still no garden audio anywhere (rule 3): the files are reference songs from the App image.
  - **Verdict:** no open High or Critical finding. P6 stays Medium, accepted, with the wider mitigations above.
- **Dependencies:** none added (stdlib and the existing hash-locked Pillow/numpy pack, Debian's ffmpeg on the runner).
- **Aikido:** this review applied Aikido's categories (secrets, workflows, dependencies, container); no Aikido result could be read from the agents' sandbox. Any finding Aikido raises on this change is to be applied, or recorded here as a false positive with the reason.
- No Critical or High finding. Verdict: acceptable.

**Review of 0.7.0 (confirmation cross-checks: Perch second opinion MOUL-54, Belgian GBIF statistics MOUL-55), 2026-11-23:**
- **Audio rule unchanged.** Perch receives the same 3-second window as an argument of one function call. There is no copy, file, log line, queue, message or database row for it. The window is dropped at the end of the analysis, as before. Enforced by:
  - a unit test: after a window is analysed, no array of its size is left in memory, and no published message mentions audio;
  - the existing tests and the e2e test: the App writes only its database files.
- **New build-time download (supply chain, Medium, mitigated).** The image build fetches Perch v2 (ONNX, 413 MB) and its labels from `huggingface.co`.
  - The URL holds a fixed repository revision.
  - Both files are pinned by SHA-256 in `app/models.lock.json`, and the existing verify step fails the build on any difference.
  - The same model file (identical SHA-256) is published by its original converter, which cross-checks its provenance.
  - Each file is checked against its fingerprint as soon as it is downloaded; a truncated or different file is deleted and fetched again (4 attempts), then the build stops. A CI build caught exactly this once (a download cut short), and the pin stopped it.
  - Never downloaded at runtime. No token or secret is involved.
- **No new Python dependency.** Perch runs on ONNX Runtime and SciPy, both already in the hash-checked lock and audited by `pip-audit` in CI. TensorFlow stays out of the image (CI check unchanged; the `birdnet` library's own Perch was rejected because it needs TensorFlow).
- **Model parsing (Low, accepted).** A crafted ONNX file could target ONNX Runtime's parser. The fingerprint pin makes a swapped file fail the build. ONNX Runtime is kept current through the lock.
- **Resource exhaustion (Low, mitigated).** Perch needs about 0.56–0.59 GB once loaded. Safeguards:
  - it checks free memory before loading;
  - it skips a run when the Pi is busy or another run is in progress;
  - it uses 2 threads;
  - it can be turned off (`second_opinion: false`).
  
  A skipped check never blocks confirmation.
- **GBIF statistics (Low).** Built in GitHub Actions from GBIF's public search API: no account, no secret, a generic User-Agent, read-only repository access. The data is public and aggregated at country level, with no coordinates and nothing about the home. A tampered file could only change which second check a bird needs; a person reviews the workflow output before committing it. The Pi never contacts GBIF.
- **Licences checked.**
  - **Perch v2:** Google DeepMind, Apache 2.0. The ONNX conversion and its hosting repository are also Apache 2.0. Redistribution in a self-built image is allowed with the licence notice, which the README gives. No non-commercial restriction.
  - **Perch labels:** scientific names (iNaturalist 2024 taxonomy) and FSD50K sound-class names. Names are facts; no restriction.
  - **GBIF data:** only records licensed CC0 1.0 or CC BY 4.0 are kept. GBIF filters on each record's own licence, and a unit test checks the filter in the manifest. Two datasets whose overall licence is CC BY-NC (iNaturalist research-grade, Birda) contribute only records their observers licensed CC0 or CC BY: about 0.3 % of the 7.45 million records. The bundle therefore carries no non-commercial clause. CC BY requires attribution: every dataset is listed in `app/crosscheck/manifest.json` with its title, licence, DOI and citation, and the README credits GBIF and the main publishers.
  - **No single GBIF download DOI.** A download DOI needs a GBIF account. Each dataset is cited with its own DOI instead. Getting a download DOI later is optional and up to the owner.
- **"Validated" observations.** GBIF's search API ignores the validation-status filter (tested). Records come from curated sources (portal records with automatic and manual validation, monitoring schemes, eBird with regional reviewers, tracking studies). Accepted: the check only decides which second check a bird needs.
- **Aikido.** No new dependency and no new secret. The new workflow is read-only (`contents: read`) and its actions are pinned by commit SHA. Any Aikido finding raised on this push is triaged in the next sprint and recorded here.
- **No Critical or High finding.**

**Pre-sharing inspection (0.6.1, MOUL-49, 2026-11-23), before the repository is shared with one more reader, history included:**
- **Secrets, whole history** (all commits of `staging`, `main` and `library-build`): no token, password, API key, private key, Home Assistant token, or stream address with a real login. Only test fakes and documentation addresses. No personal email address in any file or commit message; commit identities are generic bot addresses.
- **Wikimedia contact:** never written in a file. While it was briefly a repository variable, the run logs show it was empty; since then it is a masked secret. The secret holds a personal address; the owner decided on 2026-11-23 to keep it for future library updates. It stays masked, is sent only to Wikimedia and is never printed or committed.
- **Personal details in history (Medium, privacy, no secret):** commits from before MOUL-49 (and one commit message) name the owner, his employer and its Jira site, his company, the camera make, model and names, the weather-station brand and the Pi model. The tip of `staging` is clean, except the team-agent file `.claude/agents/designer.md`, which names the employer. Removing them from history needs a history rewrite: the owner decides.
- **Access for a collaborator:** read access is enough to read and run the code. Write access would let someone push to `staging`, which the Pi installs from and which runs the workflows holding the repository secrets: grant it only with branch protection and a review rule.
- **Workflows:** actions pinned by commit hash, read-only by default, write only in the two library "save" jobs (to `library-build`, running no project code), no `pull_request_target`. `pip-audit` now also covers the two tool locks.
- **Aikido:** findings are not visible from the team's session; none is recorded as open.
- No Critical or High finding.

**Review of 0.6.0 (full bird library in the App, MOUL-42, MOUL-44), 2026-11-23:**
- **What ships:** 164 Home Assistant renditions (about 6 MB; at most 480 px, JPEG) of public-domain plates from Wikimedia Commons, and `app/library/catalogue.json` with a credit per drawing and the IUCN category (Wikidata, CC0). 163 come from the full build saved on `library-build/build/` (owner's approval, 2026-11-23); the hoopoe comes from the already-reviewed demo pack (`--extra`), because it is not on the regional list. No song is bundled (xeno-canto now needs a key the owner has not created). Every file is still public domain; the Commons page of each plate is linked from the manifest and the contact sheet.
- **Same path as before, no new access.** The App still reads only files inside its image; the Pi fetches nothing from the internet and no audio is touched (rule 3 unchanged). No new dependency in the App or the pipeline. The only workflow change prints the App image size as a notice on the run (no secret, no network).
- **Crop boxes** for the 33 multi-species plates are tied to the exact Commons file, so a different plate never gets a wrong box; the installer refuses any multi-species plate without a reviewed box. The installer's `--extra` only fills species with no drawing; it never replaces a full-build drawing.
- **Integrity:** each installed file's SHA-256 is recorded in `docs/illustrations/manifest.json` (`sha256_ha`); the build ran in GitHub Actions from hash-pinned Pillow and numpy, and the images were decoded again locally by the same Pillow version for review.
- **Rule 10:** the contact sheet, coverage report and manifest hold only species, plate titles, Commons links and credits; nothing about the household. The Wikimedia contact is not in any of them.
- **Accepted Low:** some plates are weak name matches or show a close relative (listed in `coverage.md`); this is a content-accuracy issue, not a security one, and the owner tracks a second review in a separate Jira story.
- **Aikido:** not visible from the development sandbox (no Aikido check or code-scanning alert on GitHub). No dependency changed, so no new advisory applies. The owner checks Aikido's dashboard; any recommendation is applied or recorded here.
- No Critical or High finding.

**Review of 0.5.2 (demo starter pack, rarity on/off sensors), 2026-11-22:**
- **What ships:** 18 Home Assistant renditions (about 0.8 MB) of public-domain plates from Wikimedia Commons, plus `app/library/catalogue.json` with credits. They come from the "demo-pack" job, saved on `library-build/demo-pack/` and installed with `tools/illustrations/install.py`, the same path the full library will take. They are reviewed on the mini contact sheet `docs/illustrations/contact-sheet.html`. The Pi still fetches nothing from the internet.
- **Build job:** separate jobs with their own concurrency group, so they cannot cancel or delay the full build. Pillow and numpy are installed with hashes (`requirements-pack.lock`). The contact comes from the secret, goes only to Wikimedia and is never printed. The write job writes only `demo-pack/` on `library-build` and never force-pushes.
- **Crop boxes** are tied to the exact Commons file, so a different plate never gets a wrong crop.
- **Rarity sensors:** three binary sensors read the existing last-bird message. They add no data and no topic.
- No Critical or High finding.

**Review of 0.5.3 (aged paper, looser crops, organic edges, French placeholder, dashboard stacks), 2026-11-22:**
- **No new dependency, no new network access.** `vintage.py` uses Pillow only (already pinned in `app/requirements.lock`). It processes only the drawings bundled in the App image; unreadable bytes are passed through unchanged. The "Gravure à venir" card is drawn locally with a bundled OFL font (the bundled English picture is removed). The Pi still fetches nothing and no audio is touched (rule 3 unchanged).
- **Pipeline:** the build step imports `vintage.py` from the same checkout (no download). Crop boxes stay tied to the exact Commons file; captions are blanked only inside the reviewed boxes.
- **Workflow change (demo pack):** the demo-pack job now also keeps its original plates (about 2.4 MB, 18 public-domain files) in its artifact, so the save job writes them to `library-build/demo-pack/originals/`. Reason: the development sandbox cannot download run artifacts, and the crops had to be checked against the whole plates. Same branch guard as before (only `library-build`, no force-push, never `staging` or `main`). Accepted Low: if the demo-pack save and the full build's save ever pushed at the same moment, one push would be refused and fail visibly; nothing is overwritten. The running full build was not touched.
- **Dashboard reference copy:** standard cards only (vertical-stack, picture-entity, markdown with `text_only`); the Mushroom chips were already reviewed. The markdown shows the App's own attributes (BirdNET names, times); Home Assistant sanitises markdown HTML.
- **Rule 10:** docs, tests and sample data stay generic.
- **Aikido:** its findings are not visible from the development sandbox (no Aikido check run or code-scanning alert on GitHub). The owner checks Aikido's dashboard; any recommendation is applied or recorded here as a false positive.
- No Critical or High finding.

**Review of the resilient full library build (MOUL-43, 2026-11-22):** retries with backoff, "failed, retry later" status, stop 15 minutes before the time limit, plate cache between runs.
- **Contact still only to Wikimedia, never printed.** Retries reuse the same request, so the header rules are unchanged (`agent_for`). Error messages and the coverage report carry only a short reason such as "HTTP 429 after 6 attempts": no URL, header or User-Agent. A test runs the download with a contact set and checks it is not printed.
- **Gentle on Wikimedia.** At most 6 attempts per request, waits from 15 s doubling to 10 min, Retry-After honoured, a slower pace after each busy answer, and no more requests if asked to wait over 15 min. One full build at a time (unchanged concurrency group). The cache means a re-run fetches only what is missing, which lowers the load further.
- **Plate cache (new, Low, accepted).** `actions/cache/restore` and `actions/cache/save`, pinned to the same commit SHA as the cache action used in CI, keep `work/originals` between full builds. GitHub scopes caches to the branch (`staging`, and the default branch for reads), so only workflows of this private repository can write them. Each entry is reused only if its file's SHA-256 matches and Commons still reports the same SHA-1 for the original; otherwise it is downloaded again. Residual risk: someone able to push workflows to the repository could plant a public-domain-looking image; the same person could already change the pipeline. Images are decoded by hash-pinned Pillow in a throw-away runner, and everything is reviewed on the contact sheet before the owner approves it.
- **Deadline.** The stop time is computed by the workflow from the job's start; it holds no secret. The save job is unchanged (no project code, only `library-build`, keeps `demo-pack/`, never force-pushes).
- **Aikido:** not visible from the development sandbox; no new dependency was added (standard library only in the pipeline change). The owner checks Aikido's dashboard; any recommendation is applied or recorded here.
- No Critical or High finding.

**Contact handling for the library downloads (owner's decisions, 2026-11-22).** Wikimedia asks automated clients for a contact in the User-Agent. Rule 10 applies: the contact itself appears nowhere in the repository.
- **First full build: temporary contact.** The owner set a personal contact in GitHub's repository settings for the first full build only. The owner first planned to delete it after that build; on 2026-11-23 he decided to keep it for future updates (still a masked secret, sent only to Wikimedia).
- **Never printed.** The contact goes only into the request header, and only to Wikimedia hosts; GBIF and xeno-canto get the generic User-Agent. The pipeline prints "contact set" instead of the User-Agent, and its progress lines show only species names and counts. A test checks the pipeline never prints the full User-Agent.
- **Secret, not variable (finding, Medium).** GitHub shows a step's environment in the run log, and hides only values stored as *secrets*. A value stored as a repository *variable* would therefore appear once, in clear, in the build step's log (visible to anyone with access to the private repository). So the workflow reads only the `WIKIMEDIA_CONTACT` secret. Until the owner stores the contact as a secret, builds run with the generic User-Agent. The owner asked to keep the variable; the team asked the owner to confirm, given this.
- **Later updates: slow mode** (follow-up story). Low request rate, backoff on 429, small batches, and only missing or changed items. The User-Agent contact becomes the private repository's GitHub address instead of a personal one (Wikimedia's policy accepts a URL), so no personal data is needed.
- Only the build step receives the contact; the write-enabled save-for-review job does not. The old run log (before this change) was checked: it held no contact.

**Review of MOUL-56 rework, French text and MOUL-57 (live screen preview), version 0.5.0:**
- **Less on the frame.** The e-ink screen no longer shows the camera or source name (owner's decision); a test checks that no drawn text contains it. Home Assistant entities and the bird log keep the source, as before.
- **French text** is a display change only: entity names, statuses and labels come from one module (`i18n.py`). Entity ids are pinned with `default_entity_id`, so automations cannot silently break when the language changes. No new data, permission or destination.
- **VS Code task (developer computer only, never the Pi).**
  - `tools/screen_preview/run.sh` creates `.venv-screen` (ignored by Git) and installs **Pillow only**, with `--require-hashes`, `--only-binary=:all:` (no build scripts run) and `--no-deps`, from `tools/screen_preview/requirements.lock` (same version as the App). That is its only network access (PyPI).
  - The watcher polls file dates and runs the renderer in a fresh local process. It opens no port and calls nothing else.
  - The preview page is self-contained: images are embedded, no external script, font or request (a test checks there is no `http` address in it). It keeps the selected view in the browser's local storage only.
  - Live Preview (Microsoft, `ms-vscode.live-server`) is pinned to `127.0.0.1` in the committed workspace settings, so the page is not reachable from the network. Like most VS Code extensions it follows VS Code's own telemetry setting; turn telemetry off in VS Code if wanted. This is developer tooling, not part of the product, so the product's no-telemetry rule is unaffected.
  - The task runs only after the person trusts the workspace (VS Code Workspace Trust).
- **Aikido-style checks:** no new dependency in the App image; the preview's one dependency is pinned with hashes. No secret anywhere.
- No Critical or High finding. **Low (accepted):** the task trusts PyPI at first run, limited by the hash pin.

**Review of MOUL-53 (provisional birds) and MOUL-52 (delay), version 0.4.0:**
- **Provisional birds** are shown before confirmation, but no rarity pill and no `rare_bird` notification fire until confirmation. Withdrawn birds are stored in the analytics table only as `withdrawn` and are never counted as confirmed. The bird log still holds only confirmed detections.
- **Delay measurement** reads the last-bird state back through the existing read-only Supervisor access (no new permission) and publishes timing figures only.
- No new finding.

**Review of MOUL-51 (analytics table) and MOUL-56 (e-ink demo screen), version 0.3.0:**
- **Analytics data stays on the Pi:**
  - text only (species, confidence, source, time, rarity, status, versions);
  - kept in the App's data folder and included in Home Assistant's App backups;
  - no network use, and no off-Pi copy, which would need a new owner decision and a security review.
- **CSV export:** written only into the App's own folder in the media folder (the existing `media:rw` mapping, finding P6), on demand from a Home Assistant button. Anyone with Home Assistant administrator access, or file access to the media folder, can read the exports: acceptable for a household, and documented.
- **Integrity:** demo and test detections can never enter the analytics table (code paths and tests). Retention cannot purge it.
- **Screen:** rendered locally with bundled OFL fonts (licences included); published as MQTT image entities. No new permission and no network.
- **New dependency:** Pillow 13.0.0, hash-locked; `pip-audit` reports no known vulnerabilities.
- No new finding.

**Review of the "save-for-review" job (owner's decision, 2026-11-22):** the "Bird illustrations" workflow may write the built library to a separate `library-build` branch, so the team can review it. Checks:
- **Narrowest permission:** the workflow default stays `contents: read`. Only the small `save-for-review` job has `contents: write`. It checks out no project code and runs none; it only downloads the run's artifact and commits it.
- **One branch only:** the target branch name is fixed to `library-build` and checked before pushing. The job never pushes to `main` or `staging`, never force-pushes, and builds the branch history commit by commit.
- **No workflow chain:** pushes made with the default `GITHUB_TOKEN` do not trigger other workflows. The illustration workflow itself only triggers on `staging`.
- **No extra secret** in that job: only the default `GITHUB_TOKEN`, which GitHub masks in logs. The build job reads the xeno-canto API key (secret, since 0.8.0) and an optional Wikimedia contact secret.
- **Pinned actions:** checkout, setup-python, upload-artifact, download-artifact and cache (restore/save, since MOUL-43) are all pinned to commit SHAs.
- **Gate:** nothing from `library-build` goes into the App on `staging` until the owner approves the contact sheet.
- Verdict: acceptable, Low residual risk (a compromised pinned action could write to that one branch).

**Review of the bird library, rarity and songs (MOUL-42/45/47/48, version 0.2.0, 2026-11-22):**
- **Licences.**
  - Plates: Commons files with a public-domain tag only (Naumann 1896–1905, Dresser 1871–96). Re-hosted NC scans and aggregator copies are excluded.
  - IUCN status: from Wikidata (CC0); no IUCN data files, whose terms restrict redistribution.
  - Songs: xeno-canto CC BY / BY-SA preferred, BY-NC(-SA) accepted for this personal, non-commercial project, ND excluded (clips are trimmed and normalised). Recordist, XC number and licence are kept per clip and shown as the credit.
- **No runtime internet.** Everything is fetched by the GitHub Actions workflow with read-only repository access, and bundled into the image. The Pi fetches nothing.
- **Reference songs are not garden audio.** The firm no-audio rule is unchanged: no camera sound is kept. The bundled reference clips of each species are a separate thing, and the docs and AGENTS.md say so explicitly.
- **New permission P6 (Medium, accepted with mitigations):** the App maps Home Assistant's media folder read-write to install the songs. It writes only `/media/mouflon_population/songs/*.mp3` copied from the image. It never lists, reads or deletes anything else, and a unit test checks that only library files end up there. Other media (for example camera recordings) could in principle be reached by the App process, so any code touching `/media` needs a security review.
- **Images** reach Home Assistant as MQTT image entities, served by Home Assistant behind its own login. No port, no file access.
- **Rarity** uses only the local bird log, the geo model and bundled IUCN data. The confirmation rule keeps unconfirmed rare candidates out of the bird log.
- **Workflow permissions:** a proposal to let the library workflow push to a review branch (contents: write) was refused by the permission system and was not pursued. The workflow stays read-only.
- **Carousel card:** not installed. Installing any frontend card needs the owner's yes; pin a version and read its changelog first.
- No Critical or High finding.

**Review of MOUL-49 (information minimisation, 2026-11-22, version 0.1.4), led by the security engineer:**
- **In-Home-Assistant docs slimmed.** `app/DOCS.md`, which every Home Assistant administrator can read, now holds only the household user guide. Installation, the token procedure, the repository address, the hub set-up and security internals moved to `docs/install.md` in the private repository.
- **App listing.** The repository address was removed from the App's `config.yaml`. Example settings use generic names and a documentation-range address (192.0.2.x).
- **Repository docs made generic.** Camera make, model and names, the hub brand, the Pi model and memory, the Home Assistant version of the household, the weather-station brand, the employer's Jira site, and personal names are replaced by generic wording ("battery cameras behind a hub", "a Raspberry Pi", "Camera 1", "Jira project MOUL", "the owner"). The threat model and findings are unchanged in substance.
- **New hard rule** in `AGENTS.md` (rule 10): docs describe the product generically.
- **Residual:** older commits still contain the previous wording. The repository is private and holds no secrets, so the owner chose to fix forward without rewriting history (accepted, Low).
- The team-agent definitions in `.claude/agents/` come from the separate product-team repository and are not product documentation; they are out of scope here.

**Review of MOUL-41 (demo mode, 2026-11-21):**
- **Nothing new leaves the Pi.** Demo mode uses no audio and no model. Since 0.1.3 (MOUL-50) it reads no Home Assistant entity at all; it publishes to the same local MQTT topics as before. It reaches no new network destination and adds no new secret.
- **Fake data cannot be taken for real.** Source names are prefixed "Démo", every payload carries `demo: true`, a "Demo mode" binary sensor exists, and the start-up log says so.
- **Integrity of the real log.** Demo detections are kept in memory and never written to the bird log, which a test proves. The settings refuse demo mode together with test mode or enabled audio sources.
- No new finding.

**Review of MOUL-40 (2026-11-21):** test mode now switches the species filter off, and a new log line names the birds the filter drops. Bird names are not sensitive and no audio is involved. A new optional setting for runs outside Home Assistant (`MOUFLON_HOME_LATITUDE`/`LONGITUDE`, used by CI) holds no secret. No new finding.

**Review of MOUL-39 (daylight listening, 2026-11-21):** the App reads one more entity (`sun.sun`), through the same read-only access. If it cannot read it, it does not listen (fail-safe for the battery). Longer listening raises the battery-drain risk (T12). The battery guard is unchanged and still applies in every mode, and its pauses are reported as "paused: battery …". No new finding.

## 3. iOS companion app (MOUL-63): threat model, Sprint 0 (2026-11-28)

Scope: the owner-only iPhone app in `ios/` described in [`architecture/ios-companion.md`](architecture/ios-companion.md). Owner's decisions (2026-11-28): the **phone's** microphone may be analysed during a walk the user starts, and **nothing audio is ever kept** (no clip switch); Cloudflare is allowed for this app only, to sync the end-to-end encrypted walk journal; an optional "My garden" link reads the garden species list from Home Assistant, read-only; the journal key lives in iCloud Keychain. **The garden rules do not change**: no audio from the cameras is ever kept, and the Pi stays without Cloudflare.

### What we protect

| Asset | Why it matters | Sensitivity |
|---|---|---|
| Sound from the phone's microphone during a walk | Voices of the owner, family and passers-by | **High** (exists only in memory, 3 seconds at a time) |
| Walk tracks and places | Reveal the home address, routines and where the owner is | **High** |
| The walk journal (species, dates, places) | Personal history; places are the sensitive part | Medium |
| Journal encryption key (iCloud Keychain) | Opens every synced page | **High** |
| Home Assistant token ("My garden", optional) | Belongs to a Home Assistant user: can read the home's states and, unless prevented, call services | **High** |
| Apple signing (App Store Connect API key) | Lets someone publish a build under the owner's name | **High** |
| Cloudflare API token and Access service token | Deploy code to, or read/write, the owner's Cloudflare | **High** |

### Where the boundaries are

```mermaid
flowchart LR
  subgraph phone["iPhone (owner only)"]
    mic["Microphone<br/>(only during a walk)"] --> mem["3-second windows<br/>in memory, then dropped"]
    mem --> models["BirdNET 3.0 + Perch<br/>on the phone"]
    models --> db[("Journal: species, time, confidence<br/>file protection: complete")]
    key[("iCloud Keychain<br/>journal key (synchronisable)")]
    local[("Keychain, this device only<br/>Access secret, Home Assistant token")]
  end
  db -- "encrypted page (AES-GCM)<br/>+ Access service token" --> edge["Cloudflare Access<br/>(edge check)"]
  edge --> worker["Worker<br/>(checks again, no logs)"]
  worker --> r2[("Private R2 bucket<br/>unreadable blobs")]
  phone -. "optional, GET only:<br/>garden species list" .-> ha["Home Assistant<br/>(existing remote access,<br/>dedicated non-admin user)"]
  gh["GitHub secrets<br/>(protected environment)"] -. "manual workflows only" .-> asc["App Store Connect<br/>TestFlight, internal only"]
  gh -. "manual deploy" .-> worker
```

### Threats and what the design does about them

| # | Threat | Risk before | Mitigation (built in the sprint that brings the feature) | Risk after |
|---|---|---|---|---|
| C1 | Walk sound is kept, leaked or synced (voices) | High | **Nothing audio is ever kept** (owner's decision): windows exist in memory only, passed to the models as function arguments, then dropped; no clip feature, no audio field in the journal, nothing in logs, backups or sync. Enforced by tests: `tests/mouflon/test_ios_guards.py` (every push) fails on any API that writes or keeps sound, on audio file names, and on audio/network/logging imports in the shared logic; `MouflonCore`'s `NoAudioTests` fail if the journal entry gains a field or one that could hold sound. iOS's microphone indicator is on during a walk; nothing listens outside a walk; automatic stop | Low |
| C2 | Tracks reveal the home address and routines | High | Precise track kept on the phone only; synced only end-to-end encrypted; the first and last 200 m of each walk are cut from every map image, drawn trace and synced track; the page shows a locality name. No offline maps (no tile cache). Online maps and place names come from Apple's services (Apple sees the map area requested, as in any map app) | Low |
| C3 | Someone reads or changes the journal on Cloudflare | High | End-to-end encryption on the phone (AES-GCM 256, CryptoKit); key never sent to Cloudflare. Access service token checked at the edge and again by the Worker; private bucket, no public URL, no CORS; random object names; rate limit. Cloudflare sees only sizes, times and IP addresses | Low |
| C4 | Telemetry or a tracking SDK | Medium | No analytics, crash or ads SDK: the guard test allows only `MouflonCore` and ONNX Runtime as packages; Worker logs, traces and analytics off; TestFlight crash reports and feedback only if the owner opts in | Low |
| C5 | Signing or Cloudflare tokens leak | High | The owner pastes them himself into GitHub secrets of a **protected environment** that needs his approval for each run; manual workflows only, from `staging` or `main`; App Store Connect key with the "App Manager" role; Cloudflare API token limited to Workers and R2 on one account; never in Git, logs, the work file or chat | Low |
| C6 | A TestFlight build reaches someone else | Medium | **Internal testing only**: the owner is the only tester; no public link, no external testers. Builds expire after 90 days | Low |
| C7 | Poisoned model or library | High | BirdNET 3.0 and Perch files checked against `app/models.lock.json` at build time (3.0 added in Sprint 1 by the Refresh pins workflow); ONNX Runtime pinned to an exact version with its binary checksum, `Package.resolved` committed; Dependabot and Aikido on the repository. **C7-a (Low, open):** `brew install xcodegen` in the manual build is not pinned; acceptable while the build is unsigned and uses no secret, to be pinned before the signing job | Low |
| C8 | Lost or stolen phone | Medium | iOS passcode and data protection; Access secret and Home Assistant token in the Keychain **on this device only**; revoke the Access service token in Cloudflare and the Home Assistant token in Home Assistant; synced pages stay encrypted | Low |
| C9 | The exception weakens the garden's privacy | High | AGENTS.md scopes the exceptions to `ios/` and narrows the audio exception to "analysed during a walk, nothing kept"; the companion never connects to the cameras or the Pi's audio; the garden's no-audio tests still run on every push | Low |
| C10 | Shared data tampered with | Low | Copied from the repository at build time; the phone never downloads the library, the statistics or the thresholds at runtime | Low |
| C11 | The Home Assistant token ("My garden") is stolen or misused | High | **Optional**: no token exists unless the owner links a garden. The owner creates it for a **dedicated, non-administrator** Home Assistant user; stored in the Keychain with "this device only, after first unlock" (never in iCloud, backups, logs or Cloudflare); sent only over HTTPS to the owner's existing remote-access address, with normal certificate checks; the app's code only sends `GET` for the garden species list. **Revocable** at once by deleting the token (or the user) in Home Assistant; "Unlink garden" in the app deletes it from the Keychain. Home Assistant cannot restrict a token to one entity or to read-only, so a stolen token could read the home's states and call services as that user: hence the dedicated user, which the owner can keep away from sensitive devices | Medium (accepted; optional feature) |
| C12 | Journal key lost with the Apple Account | Medium (availability) | Key in **iCloud Keychain** (synchronisable, end-to-end protected by Apple), so a new iPhone gets it automatically. If the owner loses his Apple Account, the synced journal cannot be decrypted by anyone: the owner's guide asks him to keep Apple Account recovery current (trusted number, recovery contact or key). Pages still on the phone stay readable | Low |
| C13 | A bundled part blocks a future store release | Low (legal) | Licence audit in the architecture §3.10: BirdNET 3.0 (Apache 2.0), Perch (Apache 2.0), ONNX Runtime (MIT), public-domain engravings, OFL fonts, GBIF (CC0/CC BY); no BirdNET 2.4 or geo model in the app; `ios/scripts/store_licences.py` drops NC, ND and unknown-licence songs from the companion's copy (tested) | Low |

### Review of Sprint 0 (2026-11-28)

- **What changed:** shared spec and fixtures (`shared/confirmation/`, per-model limits since the owner's decisions), the Swift package `ios/MouflonCore` (pure logic: no audio, no network, no file writes, no logs), an empty SwiftUI shell with a French/English String Catalog, a workflow, three small pure functions extracted from the Pi's code with unchanged behaviour, guard tests on the iOS sources, a store-licence filter for songs, and a model-agreement tool that only reads the repository's test recordings.
- **Secrets:** none in the commits. The bundle id and team id live in `ios/Config/Local.xcconfig`, ignored by Git; docs use `<BUNDLE_ID>`, `<TEAM_ID>`, `<ACCESS_CLIENT_ID>`, `<HA_TOKEN>` style placeholders.
- **Workflow:** `contents: read`, no secret, checkout pinned by commit, the macOS job only on demand.
- **Dependencies:** none added on the Pi or in the Swift package.
- **Garden:** the Pi's App defaults are unchanged (now checked against the `birdnet-2.4` entry); the garden's no-audio tests still pass.
- **Aikido:** not visible from the development sandbox; the owner checks its dashboard on the draft pull request. Any recommendation is applied or recorded here as a false positive.
- **Verdict:** no open High or Critical finding. One Low (C7-a). One Medium accepted by design (C11, only if the owner links a garden).

## 4. Screen Pi (MOUL-58): threat model and review (2026-11-28)

The screen Pi is a small Raspberry Pi that pulls the screen page from Home Assistant and shows it on an HDMI screen (architecture §8.2). It handles no audio and no detection data other than the rendered page.

### What we protect

- The **Home Assistant token** of the screen's user: whoever holds it can act in Home Assistant as that user.
- The **home network**: the screen Pi is one more device on it and must not become a way in.
- **Availability** of the screen, and the SD card's life.

### Where the boundaries are

```mermaid
flowchart LR
  subgraph Home["Home network"]
    ha["Home Assistant<br/>(non-admin 'screen' user)"]
    subgraph SPi["Screen Pi"]
      fw["nftables: inbound dropped<br/>(SSH key-only allowed)"]
      svc["mouflon-screen service<br/>unprivileged, sandboxed,<br/>private addresses only"]
      tok[("Token: root-only file,<br/>systemd credential")]
    end
  end
  internet["Internet"]
  tok --> svc
  svc -- "GET state + image<br/>Bearer token, no redirects" --> ha
  SPi -. "OS updates, time only<br/>(not the service)" .-> internet
  internet -. "no inbound" .-x fw
```

### Threats and what the design does about them

| # | Threat | Risk before | Mitigation | Risk after |
|---|---|---|---|---|
| S1 | **Token stolen and misused.** Home Assistant cannot limit a token to one entity or to read-only: a token can read every state and call services as its user | High | A **dedicated non-administrator user** (admin-only APIs and settings are refused); the guide asks for "local network only" logins. The token is stored root-only (mode 600), handed to the service as a systemd credential, never in a URL, a log, the settings file, the work file or Git; the program refuses a token file any user can read (600, or systemd's 440 credential, are accepted); logs pass through a filter that masks it; the paste prompt hides it. The program only sends two kinds of `GET`. **Revocable** at once by deleting the token or the user; the guide explains both | Medium (accepted: the platform cannot scope tokens; non-admin user is the mitigation) |
| S2 | Token sent somewhere else (redirect, proxy, wrong address, internet) | High | Redirects refused (the `Authorization` header would otherwise follow them); environment proxies ignored; the settings refuse a public IP, a path or a login in the address; the service may only reach loopback, link-local and private ranges (`IPAddressDeny=any` + allow-list), so even a mistaken public address fails | Low |
| S3 | Token read on the home network (plain HTTP inside the house) | Medium | Home network and Wi-Fi encryption only; HTTPS with a private certificate is supported (`ca_file`) if the owner's Home Assistant has one; non-admin user limits the damage; revocable | Low (accepted for a home network) |
| S4 | Someone on the network attacks the screen Pi | High | No listening service except SSH, **key-only**, no root login, no forwarding; nftables drops all other inbound traffic; Bluetooth off; SSH can be turned off entirely | Low |
| S5 | A malicious or broken image crashes or exploits the decoder | Medium | Image only from the owner's Home Assistant, after authentication; size capped (10 MB, 4096 × 4096), PNG or JPEG only, checked before decoding; Pillow from the OS, kept patched by automatic updates; the service has no capabilities, a read-only system, and only the framebuffer as a device | Low |
| S6 | Outdated system on an unattended device | High | Automatic security updates daily (Debian, Debian security, Raspberry Pi archives) with an automatic restart at 04:30 when needed; no pip packages to forget | Low |
| S7 | Telemetry or a cloud dependency | Medium | The program talks only to Home Assistant; the OS only to its update and time servers; Raspberry Pi Imager's optional telemetry is switched off in the guide | Low |
| S8 | Screen dark or frozen (availability) | Low | systemd watchdog (120 s) and automatic restart; hardware watchdog for a frozen Pi; offline page with retries; logs in RAM and no swap file to spare the SD card | Low |
| S9 | The garden App gains an attack surface | High | Nothing changes on the Home Assistant Pi: no new port, no new App option; the screen Pi uses Home Assistant's existing API behind its login | Low |
| S10 | Lost, stolen or discarded screen Pi | Medium | Revoke the token or delete the `screen` user in Home Assistant (guide, "Remove or revoke"); `uninstall.sh` shreds the token file; the card holds no other secret (the SSH key stays on the owner's computer) | Low |

### Review of version 0.1.0 (2026-11-28)

- **Code:** `screen_pi/mouflon_screen/` uses only the Python standard library and Pillow (a test enforces the allow-list). Two `GET` requests with a timeout, no redirects, no proxies, size limits, content-type and format checks before decoding. The token never appears in URLs, exception messages, logs or `repr` (tests). No file is written except by the optional `file` display backend.
- **Setup:** the systemd unit's hardening and the installer's protections (logs in RAM, automatic updates, firewall, key-only SSH, hardware watchdog, no pip, no `curl`) are checked by tests. The installer stops before turning off SSH passwords if the admin user has no SSH key, so the owner cannot lock himself out. The token prompt does not echo, writes through a private temporary file (umask 077) and never prints the token.
- **Dependencies:** none added to the repository's Python packages or locks. On the Pi: `python3`, `python3-pil`, `unattended-upgrades`, `nftables`, all from the OS archives.
- **Garden App:** unchanged.
- **Aikido:** not visible from the development sandbox; the owner checks its dashboard on the pull request. Any recommendation is applied or recorded here as a false positive.
- **Verdict:** no open High or Critical finding. One Medium accepted by design (S1, Home Assistant cannot scope tokens; a dedicated non-admin user is the mitigation). One Low accepted (S3, plain HTTP inside the home network).

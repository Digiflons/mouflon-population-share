# Architecture — Mouflon Population

Status: **approved by the owner on 2026-11-21** (sprint zero "takeover + architecture" closed). Updated the same day with the owner's answers and the facts from the owner's Home Assistant. Jira: epic MOUL-4. Changes from now on need an architecture decision recorded in a work file.
Owner: architect. Threat model: [`../security.md`](../security.md). Work file: [`../work/2026-11-21-takeover-and-architecture.md`](../work/2026-11-21-takeover-and-architecture.md).

Nothing in this page is built yet. It describes what we propose to build next, so the owner can say yes, no or "change this" before any code is written.

## 1. In one paragraph

A small program, the **detector**, runs on the Raspberry Pi next to Home Assistant, as a Home Assistant **App** (the new name, since Home Assistant 2026.2, for what used to be called an "add-on"). It listens to the sound of the two outdoor battery cameras (as a proof of concept, see §3.2), cuts it into 3-second pieces, asks the BirdNET model "is there a bird, and which one?", and only tells Home Assistant the answer ("Eurasian Blackbird, 87 % sure, Camera 2, 07:42"). The sound itself is never saved and never leaves the house. Home Assistant turns each answer into normal Home Assistant entities and events, so a dashboard on a dedicated screen can show the birds and automations can react to them. The same program can also turn a list of detections into a simple web page, which is how we preview it here in Claude without a Raspberry Pi.

### Firm rule: no audio is kept

**Decided by the owner on 2026-11-21: no sound is ever kept.** The App holds 3 seconds of sound in memory at a time, analyses it and drops it. It never writes sound to disk, logs, history, backups or messages, and never sends it anywhere. The only thing kept is the **log of detected birds**: species, confidence, source, and time. There are no bird clips and no "replay the song" feature. Changing this rule would need a new decision by the owner and a new security review.

## 2. The big picture

```mermaid
flowchart LR
  subgraph House["Home (local network only)"]
    cam1["battery camera<br/>'Camera 1' (battery)"]
    cam2["battery camera<br/>'Camera 2' (battery)"]
    hub["camera hub<br/>(wakes the cameras,<br/>serves their streams)"]
    weather["weather station<br/>wind + rain"]
    subgraph Pi["Raspberry Pi — Home Assistant OS"]
      sensors["Home Assistant sensors<br/>camera battery %, wind, rain"]
      subgraph App["Mouflon Population App (one container)"]
        intake["Audio source (swappable)<br/>ffmpeg: sound only, 48 kHz mono,<br/>kept in memory"]
        guard["Guards<br/>sunrise to sunset,<br/>battery stop threshold,<br/>wind / rain pause"]
        model["BirdNET 2.4 model<br/>3-second windows"]
        filter["Filters<br/>confidence, local species list,<br/>human sounds dropped"]
        store[("Detection log<br/>species, confidence, source, time<br/>NO audio")]
        page["Detections page<br/>(plain HTML, via Ingress)"]
      end
      mqtt["MQTT broker<br/>(Mosquitto App)"]
      ha["Home Assistant core<br/>entities, events, history"]
      dash["Birds dashboard"]
    end
    screen["Dedicated screen<br/>(bought after the proof of concept)"]
  end
  cam1 & cam2 -- "wireless" --> hub
  hub -- "RTSP, view-only Hub user<br/>(local network only)" --> intake
  weather --> sensors
  hub -- "battery level" --> sensors
  sensors -- "read only" --> guard
  guard -- "listen / pause" --> intake
  intake --> model --> filter
  filter --> store --> page
  filter -- "detections (text only)" --> mqtt --> ha --> dash
  page -. "embedded in" .-> dash
  dash -.-> screen
```

## 3. Decisions and the options we compared

### 3.1 How it is packaged on the Pi

| Option | What it means | For | Against |
|---|---|---|---|
| **A. Home Assistant App (recommended)** | Our own container, installed and updated from Home Assistant's "Apps" page, managed by the Supervisor | One-click install/update/backup from Home Assistant; settings form in the HA interface; secrets stored by HA; Ingress gives a page inside HA without opening a port; can be limited to the Pi's own network | Needs Home Assistant OS or Supervised (to confirm, see open questions); a container image to build for arm64 |
| B. Custom integration (Python code inside Home Assistant itself) | Our code runs inside the Home Assistant process | No separate container | BirdNET needs heavy maths libraries (ONNX Runtime / LiteRT, numpy, librosa) that would have to live inside Home Assistant's own Python and can clash with it; continuous audio analysis would compete with Home Assistant on the same process and could slow or crash it; harder to test outside HA. **Rejected.** |
| C. Separate container next to HA (Docker Compose) | Same container as A, started by hand | Works if Home Assistant is the "Container" install type (no Apps page) | Updates, backups and settings by hand; needs an MQTT login written in a file |

**Decision (proposed):** build **one container image** that is published to Home Assistant as an **App (A)**. Because it is a normal container, option C comes for free as a fallback and as our test setup. Option B is rejected for stability and dependency reasons.

### 3.2 How the sound gets in (cameras) — proof of concept

**Proof-of-concept setup:** two outdoor **battery cameras** that connect through a **camera hub**, which is already linked to Home Assistant. There are no indoor cameras in Home Assistant.

**Decision (owner):** use these two cameras, through the camera hub, as a **proof of concept** (Jira MOUL-37), with the audio source kept swappable (MOUL-13).

**The catch: battery cameras sleep.** They only stream when something wakes them (motion, the app, or a stream request through the hub). Listening continuously keeps them awake and drains the battery, possibly in days. So the proof of concept is designed around the battery:

- **Stream path (as built, decision 2026-11-21 in the build sprint):** the App reads each camera's stream **directly from the camera hub over RTSP**, on the local network, with a **separate view-only Hub user** that the owner creates and whose password the owner types into the App's settings themselves. The first design went through Home Assistant's built-in go2rtc, but that go2rtc only listens inside Home Assistant and names its streams internally, so an App cannot rely on it. The Hub login is stored by Home Assistant with the App's settings, masked in every log line and never in the repository. ffmpeg keeps the sound only, 48 kHz mono, in memory, in 3-second pieces. **Nothing is written to disk.** First step of MOUL-37: check that the hub's RTSP option is on and that the sound track is present.
- **Continuous listening during the day (owner's decision, 2026-11-21, MOUL-39):** by default the App listens **continuously from sunrise to sunset**, using Home Assistant's sun entity (`sun.sun`). If the sun's position cannot be read, it does not listen. Fixed listening windows (for example 05:30–08:30 and 18:00–20:00) and "always" remain available as settings. This drains the battery faster than the first proposal, so the battery guard below will act more often. Each camera's status then says **"paused: battery …"** with the reason.
- **Battery guard with a stop threshold:** the App reads each camera's battery level from Home Assistant (the camera integration provides it). Below the **stop threshold** (proposal: 40 %), the App stops waking that camera and raises an alert in Home Assistant. It resumes only above a restart level (proposal: 60 %, after charging). It also stops if the battery falls faster than a set rate (proposal: more than 15 points per day).
- **Weather guard:** the App reads wind speed and rain from the weather station already in Home Assistant. When it is windy (proposal: gusts above 25 km/h) or raining, it pauses. Wind and rain noise cause false detections, birds sing less, and the battery is spared.
- **Measuring the drain:** during the proof of concept, a small Home Assistant history chart tracks battery % per camera against listening minutes. **Exit criterion** (to agree with the owner): if keeping the windows above costs more than about one recharge a month, or the cameras' motion recording suffers, we switch source.
- **If the drain is too heavy, switch source** (decision in MOUL-13). The candidates, in order of simplicity:
  1. a **dedicated outdoor microphone**, either USB on the Pi or a small network microphone streaming over RTSP. It is always on, needs no battery and gives the best sound.
  2. a **mains-powered camera** with a microphone, which streams continuously.
  3. a solar panel for the battery cameras, which reduces the drain but does not remove it.

**Swappable source, by design.** The App talks to one simple "audio source" interface: *give me the next 3 seconds of sound*, plus *are you available?*. Each kind of source is one small plug-in:

```mermaid
flowchart LR
  subgraph Sources["Audio sources (one plug-in each)"]
    hubsrc["camera hub stream<br/>(proof of concept)"]
    rtsp["Any RTSP stream<br/>(mains camera, network microphone)"]
    usb["USB microphone on the Pi"]
    file["Recorded file<br/>(test mode)"]
  end
  guard["Guards<br/>daylight · battery · weather"]
  det["Detector<br/>(same for every source)"]
  Sources --> guard --> det
```

Changing the source is a setting in the App's form, not a rewrite. The battery guard only applies to battery sources.

```mermaid
sequenceDiagram
  participant H as Home Assistant sensors
  participant A as App guards
  participant R as camera hub
  participant C as Battery camera
  participant M as BirdNET + filters
  participant Q as MQTT → Home Assistant
  A->>H: sun above the horizon? battery above threshold? wind and rain OK?
  alt all good
    A->>R: open the camera's RTSP stream (view-only Hub user)
    R->>C: wake up and stream
    loop every 3 seconds while the window is open
      R->>M: 3 s of sound (in memory, then discarded)
      M-->>Q: bird detections only (species, confidence, source, time)
    end
    A->>R: close the stream at the end of the window, or on battery or weather stop
    C-->>C: back to sleep
  else battery low, windy or raining
    A-->>Q: camera "paused" with the reason (an alert when the battery is low)
  end
```

### 3.3 How detections become Home Assistant things

**Decision (proposed): MQTT with Home Assistant "MQTT discovery".** The App publishes small text messages; Home Assistant creates the entities by itself. This is the standard way local devices talk to Home Assistant, it works the same for option A and C, and it keeps the App and Home Assistant loosely coupled (either can restart without breaking the other). **The owner approved the Mosquitto App** (none installed yet; set-up in MOUL-23). The App gets the broker's address and its own login **automatically from the Supervisor** (the Mosquitto App shares them with Apps that ask), so the owner does not type an MQTT login into this App. Separately, the App **reads** a few Home Assistant states (camera battery, wind, rain, home location, sun times) through the Supervisor-provided access, with no long-lived token.

Entities created (one device "Mouflon Population", plus one per camera):

| Entity | Example value | Use |
|---|---|---|
| `event.mouflon_population_bird_detected` | event with species, scientific name, confidence, source, time | Automations ("notify me when a woodpecker is heard"), logbook |
| `sensor.mouflon_population_last_bird` | "Eurasian Blackbird" (+ details as attributes) | Dashboard |
| `sensor.mouflon_population_species_today` | 14 (number of different species today) | Dashboard |
| `sensor.mouflon_population_detections_today` | 132 | Dashboard |
| `binary_sensor.mouflon_population_<camera>_listening` | on / off | Shows whether a camera is being listened to |
| `sensor.mouflon_population_<camera>_status` | listening / paused: battery / paused: weather / outside window / offline | Explains why a camera is not listened to |

What is **never** sent or stored (firm rule above): sound, human-related classes (BirdNET has "Human vocal", "Human whistle" and similar labels — they are dropped inside the App), the camera addresses or passwords.

### 3.4 The dedicated screen

**Decision (owner): the screen will be bought after the proof of concept. No screen work is planned before then.** Until the device is chosen, the design stays device-agnostic. Anything that can show a Home Assistant dashboard in a browser will work: a tablet, a small HDMI display on the Pi, or a touch display.

What the screen will show is already decided, and it needs no special hardware:

1. **A "Birds" dashboard in Home Assistant**, made only of standard cards fed by the entities above. No code.
2. **The App's own "Detections" page**: plain HTML from the App's history, reachable inside Home Assistant through Ingress (no extra port), and embeddable in the dashboard.
3. Kiosk mode on whichever device is bought.

During the proof of concept, the owner sees the detections in the normal Home Assistant app on a phone or computer. The designer is only needed when the owner wants the screen to look nice (Liquid Glass).

### 3.5 The two test environments

```mermaid
flowchart TB
  samples[("Sample detections<br/>(JSON file in the repo,<br/>made from the BirdNET example recording)")]
  subgraph E1["Environment 1 — Preview in Claude (no Pi needed)"]
    render["Same page generator as the App"]
    html["preview/index.html<br/>static page, opened from Claude"]
  end
  subgraph E2["Environment 2 — Inside Home Assistant"]
    ha2["Home Assistant on the Pi<br/>(or a test HA in Docker)"]
    app2["App in 'test' mode:<br/>plays a recorded file instead of a camera"]
    real["Then: real camera streams"]
  end
  samples --> render --> html
  samples -. "same format" .-> app2
  app2 --> ha2
  real --> ha2
```

- **Preview (environment 1):** a sample detections file is committed to the repo; the same code the App uses to draw its Detections page turns it into a static HTML page. Every change can be looked at here in Claude without a Pi, a camera or a model download.
- **Inside Home Assistant (environment 2):** the App has a "test" setting (the *recorded file* source) that replays a recorded sound file (the BirdNET example recording) as if it were a camera — so the whole chain can be checked without waking the battery cameras — so Home Assistant gets real detections without anyone near a microphone. Once that works, switch to the real cameras. For automated tests we can also start Home Assistant + Mosquitto in Docker on GitHub's servers and check the entities appear.
- The automated test suite keeps running on every push to `staging` (ruff + pytest + dependency audit).

### 3.6 Fitting on the Raspberry Pi

**Target hardware:** a **Raspberry Pi** running Home Assistant OS; a recent model with plenty of memory is comfortable for this job.

| Item | Budget we design for | Why |
|---|---|---|
| Memory used by the App | ≤ 1 GB | Home Assistant and its other Apps (including Mosquitto) need roughly 1.5–2 GB |
| Processor | ≤ 1 of the 4 cores on average for 2 cameras | Real time means analysing 3 s of sound in well under 3 s per camera; no listening at night halves the average |
| Disk | ≤ 1 GB (model + history), no audio stored | Limits SD card / SSD wear |

Which BirdNET model:

| Model | Size | Runs with | Licence | Fit for the Raspberry Pi |
|---|---|---|---|---|
| **BirdNET 2.4, TFLite FP16 (chosen to start)** | tens of MB | LiteRT (small, no full TensorFlow) | CC BY-NC-SA 4.0, non-commercial: **OK, the owner confirmed personal non-commercial use** | Light, proven on Raspberry Pis |
| BirdNET 3.0, ONNX FP32 (upstream default) | ~345 MB | ONNX Runtime (has arm64 builds) | Apache 2.0 + acceptable use policy | Fits on a Pi with 8 GB; newer and likely more accurate but ~3× heavier — candidate after the benchmark |
| Perch v2 (`birdnet` library) | ~380 MB | TensorFlow ≥ 2.20 | Apache 2.0 | Not usable: the image must not contain TensorFlow |
| **Perch v2, ONNX FP32 no-DFT (second opinion since 0.7.0, §11)** | 413 MB | ONNX Runtime (already in the image) | Apache 2.0 | +0.56–0.59 GB memory once loaded; run only for birds in confirmation |

**Decision:** start with **BirdNET 2.4 TFLite FP16** through LiteRT. The benchmark on the Pi (MOUL-12) then decides whether 3.0 becomes the default; with enough memory, it is not the limit, so the decision is about speed and accuracy. The geo model ("which species live here this week") filters the species list using **Home Assistant's home location**, which **The owner approved**. The location is read on the Pi and never leaves it.

The App image must **not** contain TensorFlow, the training tools or the desktop interface: they are what makes the upstream image several gigabytes (MOUL-5).

#### Licence

The owner confirmed (2026-11-21) that Mouflon Population stays a **personal, non-commercial project**, not run under a company. That makes the BirdNET 2.4 and geo models (CC BY-NC-SA 4.0) usable. If this ever changes, the models need a new licence review before any commercial use.

### 3.7 What we keep and drop from the imported code

| Part of BirdNET-Analyzer | Decision | When |
|---|---|---|
| `analyze/`, `model_utils.py`, `audio.py`, `config.py`, `utils.py`, `logs.py` | **Keep** — the heart of the detector (we will add a "stream" mode next to the "files" mode) | — |
| `species/` + geo model | **Keep** — local species list | — |
| Example recording `birdnet_analyzer/example/` | **Keep** — used by the preview and the HA test mode | — |
| Test data submodule `tests/data` | **Keep** | — |
| `gui/` (desktop app, Gradio + pywebview) and `lang/` | **Drop** from the Pi image now (security finding: it can serve any file of the machine); remove from the repo once the stream mode works | Next sprint |
| `train/`, `embeddings/`, `search/`, `segments/`, `evaluation/` | **Drop** from the Pi image; keep in the repo for now (useful if the owner later trains a model on recordings of the garden) | Decide later |
| Upstream Sphinx docs `docs/*.rst`, `docs/_static` (28 MB, incl. audio guides) | Keep for now as reference; remove later | Decide later |
| Release workflows (PyPI, winget, Linux packages, docs site) | **Removed now** — they publish under the BirdNET team's names | Done this sprint |

### 3.8 Team stack rule (React + Redux, Hono on Cloudflare Workers)

**Decision: the standard web stack does not apply to this product, by design.**

- The product runs **on the Pi, inside the house, offline**. Cloudflare Workers would mean sending private household sound (or at least detections) out of the house — the threat model forbids the sound, and there is no need for the detections.
- BirdNET and its maths libraries are **Python**; rewriting the analysis in TypeScript is not realistic.
- The only screen is a Home Assistant dashboard plus one plain HTML page. A React + Redux front end would add a build chain for a page with a list on it — over-engineering.
- **Where the standard would come back:** if the owner later wants a rich interactive bird site (statistics, photos, sharing outside the house), that site would follow the standard stack (React + Redux, Hono on Cloudflare Workers), reading only anonymised detections that the owner chooses to publish. That would be a new architecture sprint.

- **No Cloudflare (confirmed by the owner, 2026-11-21).** This project does not use Cloudflare for now: everything runs locally on the Pi. When the owner wants to look at the detections away from home, the owner uses the **existing Home Assistant Cloud** remote access, which shows the same Home Assistant dashboard and Detections page behind the owner's Home Assistant login. The project adds no new cloud service, and sound never goes through it (there is none to send: no audio is kept).

Stack for this product: Python 3.13 (upstream code), ffmpeg, LiteRT / ONNX Runtime, SQLite, MQTT, Home Assistant App packaging (Docker, arm64).

- **Exception: the iOS companion (owner's decision 2026-11-28, MOUL-63, §12).** The owner-only iPhone app is Swift/SwiftUI, and only its walk journal syncs to the owner's Cloudflare (Worker + private R2, end-to-end encrypted). The garden App above is unchanged: Python, offline, no Cloudflare.

## 4. The App's inside (as built, version 0.1.0)

The App lives in `app/` (the Home Assistant App folder) with its Python package in `app/src/mouflon_population/`. It uses the `birdnet` library directly, **not** the imported `birdnet_analyzer` package (which would pull in TensorFlow).

```mermaid
flowchart TB
  opts["App settings<br/>(Home Assistant form → /data/options.json)"] --> config["config.py<br/>validation, passwords registered for masking"]
  subgraph pkg["mouflon_population"]
    config
    sources["sources.py<br/>StreamSource (RTSP via ffmpeg) · FileSource (test)<br/>reconnection with growing delay"]
    guards["guards.py<br/>daylight (sun.sun) or windows ·<br/>battery · weather"]
    ha["ha.py<br/>read-only Supervisor access:<br/>states, home location, MQTT details"]
    detector["detector.py<br/>BirdNET 2.4 FP16 on LiteRT<br/>drops human / non-bird classes,<br/>confidence + local species filter"]
    birdlog[("birdlog.py<br/>SQLite: species, confidence,<br/>source, time — no audio")]
    mqtt["mqtt_publisher.py<br/>discovery, event, statuses"]
    service["service.py<br/>one thread per source"]
    masking["masking.py<br/>logins removed from every log line"]
    preview["preview.py<br/>plain HTML page from the log"]
    analytics[("analytics.py<br/>permanent table, CSV export")]
    screenr["screen.py<br/>e-ink demo screen"]
    rarity["rarity.py<br/>rarity + confirmation (4 checks)"]
    perch["second_opinion.py<br/>Perch v2 on ONNX Runtime"]
    local["local_check.py<br/>bundled GBIF weekly statistics"]
  end
  config --> service
  ha --> guards
  service --> sources --> detector --> rarity --> birdlog
  rarity --> perch
  rarity --> local
  guards --> service
  detector --> mqtt
  birdlog --> preview
  detector --> analytics
  birdlog --> screenr
  mqtt --> broker["Mosquitto → Home Assistant"]
```

| Piece | Jira | Notes |
|---|---|---|
| Image without desktop UI, training tools, TensorFlow | MOUL-14 | Checked in CI: `tensorflow`, `gradio`, `webview`, `birdnet_analyzer` cannot be imported in the image |
| Pinned base images, no admin rights | MOUL-15 | Base image by digest; the App drops to an unprivileged user with no capabilities |
| Model fingerprints | MOUL-16 | `app/models.lock.json`; the image build fails if a model file differs |
| Lock file | MOUL-17 | `app/requirements.lock`, every package hash-checked |
| Stream reader with reconnection | MOUL-19 | Delay doubles from 2 s up to 2 min |
| Replay-file test mode | MOUL-20 | Bundled 60 s excerpt of the BirdNET example recording |
| Credentials masked | MOUL-21 | Logins in URLs and every registered password are replaced by `***` |
| Human voices discarded | MOUL-25 | Plus every non-species class (dog, engine, siren…) |
| MQTT discovery entities, bird event | MOUL-23, MOUL-24 | Entity ids in §3.3 |
| Species filter | MOUL-26, MOUL-40 | Geo model 2.4, home location, BirdNET week; refreshed daily. **Off in test mode** (the test recording is North American); every drop is counted in the log |
| Bird log | MOUL-28 | Retention 365 days by default |
| Daylight listening | MOUL-39 | Sunrise to sunset from `sun.sun` (default); windows or always as settings; unknown sun = no listening |
| Battery watch | MOUL-37 | Stop below 40 %, resume above 60 %, max 15 %/day, unknown or older than 6 h = no listening |
| App packaging | MOUL-18 | `repository.yaml` + `app/config.yaml`; built on the Pi, nothing published |
| Preview page | MOUL-31 | `docs/preview/index.html` from `app/samples/detections.json` (sample data) |
| Demo mode | MOUL-41 | `demo.py`; fake data marked everywhere, never in the bird log |
| HA + Mosquitto in CI | MOUL-32 | "App image" workflow: real Home Assistant 2026.8.1, Mosquitto and the App in test mode |

**Demo mode (MOUL-41, version 0.1.2).** Until the cameras' sound works, a separate mode fills Home Assistant with invented detections of common Belgian garden birds. It uses no audio and no model. **It is never night in demo mode (MOUL-50, version 0.1.3):** activity runs on a compressed 45-minute "day" with a busy dawn wave, a quieter middle and a busy dusk wave, and never drops below 20 % of the peak, whatever the real sun. Real listening keeps following sunrise to sunset. It runs instead of the listening service, never alongside it, and the settings refuse demo mode together with test mode or enabled sources.

```mermaid
flowchart LR
  opts["Settings: demo mode on<br/>(test mode off, sources disabled)"] --> runner["demo.py — DemoRunner<br/>invented Belgian garden birds,<br/>compressed 45-min day,<br/>never night"]
  runner -- "demo: true, sources 'Démo …'" --> mqtt["MQTT → Home Assistant<br/>same entities + 'Demo mode' sensor"]
  runner --> mem[("Demo counters<br/>in memory only")]
  log[("Real bird log<br/>SQLite")] -. "never written by demo mode" .- runner
  off["Demo mode off → restart"] --> reset["Last bird, counters reset from the real log;<br/>Démo entities removed; Demo mode sensor off"]
```

The reference Home Assistant dashboard is in `docs/home-assistant/` (see `docs/install.md`).

**Installing on the Pi.** The repository **stays private (owner's decision, 2026-11-21)**. Home Assistant reads it with a **fine-grained, read-only GitHub token that the owner creates and pastes themselves**. The token is limited to this repository, with *Contents: read-only* and an expiry date. The repository address the owner adds in Home Assistant has the form `https://x-access-token:<TOKEN>@github.com/<OWNER>/<REPOSITORY>#staging`, where `<TOKEN>` is a placeholder (the form without `x-access-token:` failed on the real Home Assistant); the `#staging` part keeps it on the staging branch. The steps are in `docs/install.md`. The Supervisor then builds the image on the Pi from `app/Dockerfile`, and nothing is published to any registry.

## 5. Questions for the owner

**All of the owner's open questions are answered, and the owner signed off the architecture on 2026-11-21 (MOUL-4 / MOUL-11).**

### For the proof of concept (to agree when it starts, MOUL-37)

- The battery stop threshold, restart level and maximum drain per day (proposals: 40 %, 60 %, 15 points per day), and the listening schedule. **Decided 2026-11-21: continuous from sunrise to sunset** (MOUL-39).
- The exit criterion that triggers switching source (proposal: more than about one recharge a month).

### Answered (2026-11-21)

| Question | Answer |
|---|---|
| Which Raspberry Pi? | A Raspberry Pi with enough memory for the chosen model |
| How is Home Assistant installed? | Home Assistant OS (Apps available) |
| MQTT broker? | None yet; Mosquitto App approved, the owner sets the login themselves (MOUL-23) |
| Which cameras? | Two outdoor battery cameras behind a camera hub; used as a proof of concept |
| Indoor cameras? | Indoor sources stay excluded by default |
| Commercial use? | No: personal, non-commercial, so the 2.4 licence is fine |
| Dedicated screen? | Bought after the proof of concept; design stays device-agnostic; no screen work before then |
| Home location for the species filter? | Yes |
| Keep short bird clips? | **No.** No audio is kept; only the detection log (species, confidence, source, time). Now a firm rule |
| Weather | A weather station's wind and rain sensors, when available, pause listening |

## 6. Jira

Project **MOUL** (). Epics: MOUL-4 Architecture sign-off, MOUL-5 Slim Pi App image, MOUL-6 Audio intake, MOUL-7 Detections into Home Assistant, MOUL-8 Detections page and screen, MOUL-9 Test environments, MOUL-10 Cleanup. Key stories: MOUL-11 open questions, MOUL-12 model benchmark, MOUL-13 audio source decision, MOUL-37 battery-camera proof of concept, MOUL-14 security finding H1, MOUL-23 Mosquitto.

## 7. Illustrated bird library, rarity and reference songs (epic MOUL-42, MOUL-47, MOUL-48; version 0.2.0, songs since 0.8.0)

Every bird is shown with a 19th-century hand-coloured plate, tagged by rarity, and can play a **reference song of its species**. Everything is prepared in GitHub Actions and bundled in the App: **the Pi never fetches anything from the internet**.

```mermaid
flowchart LR
  subgraph CI["GitHub Actions — 'Bird illustrations' workflow (manual / on change)"]
    geo["Geo model 2.4<br/>Belgian species over a year"] --> wd["Wikidata (CC0)<br/>synonyms, IUCN status"]
    wd --> commons["Wikimedia Commons<br/>Naumann plates (PD), Dresser as fallback"]
    cache[("Plate cache<br/>from earlier runs")] -. "reused if checksum matches" .-> commons
    commons -- "busy: retry with backoff,<br/>else 'failed, retry later'" --> build["Clean crops (crops.json),<br/>paper tone kept, HA + e-ink sizes,<br/>contact sheet + coverage"]
    build -- "saved even when the run<br/>stops 15 min before its limit" --> review[("library-build branch<br/>build/ + demo-pack/")]
    libsp["Installed library's species<br/>(songs-only run)"] --> xc["xeno-canto API v3 (owner's key)<br/>reference songs: CC0 / BY / BY-SA,<br/>BY-NC(-SA) for the garden only, never ND"]
    geo --> xc
    xc --> clips["loudest 12 s, normalised,<br/>mono MP3 + credits manifest"]
    clips --> songsrev[("library-build branch<br/>songs/")]
  end
  review -- "install.py after the owner's approval<br/>(full build; demo pack only fills gaps)" --> lib[("app/library/<br/>catalogue.json, images/, songs/")]
  songsrev -- "install.py --songs" --> lib
  lib --> app["App on the Pi"]
  app -- "image entities over MQTT" --> ha["Home Assistant<br/>serves the drawings itself"]
  app -- "copies songs to /media/mouflon_population" --> media["HA media folder"]
  app -- "current song of each tile<br/>songs/tiles/last-bird, today-1..6" --> media
  tap["Tap a drawing on the dashboard<br/>(phone or tablet)"] -- "navigate: HA media page,<br/>'this device' player" --> media
  media -- "signed-in, signed link" --> device["Plays on the device<br/>showing the dashboard"]
  script["Optional: script.mouflon_play_song<br/>(buttons, automations)"] -. "media_player.play_media" .-> speaker["Fixed speaker<br/>(song_player, empty by default)"]
  app -- "rarity tags, rare_bird event" --> ha
```

**Sources and licences (security engineer).**
- Plates: Naumann, *Naturgeschichte der Vögel Mitteleuropas* (1896–1905), from the Commons originals. Only files with a public-domain tag are used, and re-hosted NC scans are excluded. Dresser, *A History of the Birds of Europe*, is the fallback (Commons category "A history of the birds of Europe", PD scans).
- IUCN categories: Wikidata property P141 (CC0), not IUCN data files.
- Songs: xeno-canto (API v3, 0.8.0). CC0, CC BY or BY-SA preferred; CC BY-NC(-SA) accepted for this personal, non-commercial garden App only. ND licences and unknown licences are excluded because the clips are trimmed and normalised; `install.py` refuses them too. Recordist, XC number, licence and link are kept per clip. The shareable copy of the library and the iOS companion keep only CC0/BY/BY-SA songs (`ios/scripts/store_licences.py` removes the others from any copied library).

**Where things live (architect decision).**
- **Resilient full build (MOUL-43, 2026-11-22).** Wikimedia throttles bulk downloads.
  - A busy answer (HTTP 429, 503 or another 5xx, a timeout, a dropped connection) is retried up to 6 times with growing waits (from 15 s, doubling, up to 10 min), honouring the server's Retry-After. The pace between requests also slows after each busy answer and recovers slowly after successes. A server asking to wait more than 15 min gets no more requests from that run.
  - A plate that still fails is reported as **"failed, retry later"**, separately from **"missing"**, which now means only "no plate found on Commons". Only a definite answer such as 404 is not retried; it is still reported as failed, never as missing.
  - The full build stops fetching **15 minutes before the job's time limit**, then builds the contact sheet and coverage report from what it has, and saves them on `library-build`. Species it did not reach are listed as "not attempted (time limit)".
  - Downloaded plates are kept in the workflow's cache, so the next run only fetches what is not there yet. A cached plate is reused only if its checksum is unchanged and Commons still serves the same original (same SHA-1).
- Originals stay out of git. They are re-fetchable from the manifest (Commons URL + checksum) and kept as a workflow artifact for review (90 days). A long-term archive in the owner's cloud drive is possible later, with the owner's yes.
- The small Home Assistant renditions (~480 px), the 12-second clips and `catalogue.json` are committed in `app/library/`, because the App image must contain them.
- E-ink renditions (480×800) are produced by the same pipeline. They will be stored when the frame hardware is chosen (MOUL-46).
- The development sandbox cannot download workflow artifacts, so the `save-for-review` job commits each build to the separate `library-build` branch (owner's decision, 2026-11-22), and the team installs from there.
- **Full library in the App (0.6.0, owner's approval 2026-11-23).** `install.py` installs `library-build/build/` and replaces the demo starter pack. `--extra library-build/demo-pack` only fills species the full build has no drawing for (the demo mode's hoopoe, not on the regional list); full-build drawings always win. A plate that shows several species is bundled only with a reviewed box in `crops.json` for that exact Commons file: 33 such plates got one (18 boxes on the right bird, 15 whole plates where the birds overlap or look alike). About 6 MB of drawings for 164 species are bundled; the Pi's storage is not a constraint.

**Showing the drawing (MOUL-45).**
- Home Assistant does not let an MQTT sensor set its own picture (`entity_picture` is blocked in MQTT attributes). Instead the App publishes each drawing as an **MQTT image entity**: `image.mouflon_population_last_bird_drawing`, plus `image.mouflon_population_today_1_drawing` … `today_6_drawing` for the six most recent species of the day. Home Assistant serves these images itself, behind its login, also through Home Assistant Cloud; there is no extra port and no file access.
- The dashboard shows each image with a `picture-entity` card **without `aspect_ratio`**, so Home Assistant never crops the plate: one vertical stack per bird (drawing, then a centred text-only legend), hero 18 columns, daily tiles 12 (three per row), gallery section `column_span: 3` (owner's layout, 0.5.3).
- **Aged paper and organic edge (0.5.3):** the App prints every drawing on a taupe paper before publishing it (`vintage.py`, Pillow only, cached per species): the plate's own paper becomes the taupe, the plate bleeds outwards in a soft blur of its own colours, and an irregular, feathered edge dissolves it into the paper. No white, no straight edge, no visible oval. The bundled files in `app/library/images/` stay plain crops; the style is applied at run time, so the full library gets it too.
- `sensor.mouflon_population_species_today` has a `species` attribute: up to 30 items, most recent first, reset at midnight. Each item holds `common_name`, `scientific_name`, `count`, `last_heard`, `image` (the slot's image entity id, or null), `credit`, `song`, `song_credit`, `song_url`, `song_hint`, `iucn` and `rarity`. Since 0.8.0 the sensor also carries `song_player` and `song_no_player` (for the optional fixed-speaker script).
- The last-bird sensor carries `credit`, `image` (the image entity id), `song`, `song_credit`, `song_url`, `song_hint`, `song_player`, `song_no_player` and `rarity`.
- Slots without a drawing get a "Gravure à venir" card ("Drawing to come" in English, from `i18n.py`), drawn by the App on the same taupe paper (0.5.3; it replaced a bundled English picture).

**Rarity (MOUL-47), computed on the Pi.**
- **Garden:** "new" (never in the bird log), "rare" (fewer than 3 distinct days in 12 months, configurable) or regular.
- **Regional:** "unusual" when the geo model's probability for this place and week is below 0.10 (configurable).
- **Global:** IUCN NT/VU/EN/CR.
- **Confirmation rule (architect):** a rare candidate counts only after **two detections at ≥ 0.75 confidence within 15 minutes** (from one source or both). Until then its status is "to_confirm", the bird_detected event says so, and nothing is written to the bird log. Once confirmed, both detections are logged and a separate **`event.mouflon_population_rare_bird`** fires once per species per day. The first rarity of the day is kept for display.
- Each tag has a label, a short label (for the future e-ink cartouche), an icon and a colour. The dashboard shows them as Mushroom chips.
- Test mode has no rarity (foreign recording). Demo mode produces occasional, clearly marked demo rarities.

**Songs (MOUL-48, songs bundled since 0.8.0).** These are **reference recordings of the species, never sound from the garden cameras** (the firm no-audio rule is unchanged).
- **Fetching (GitHub Actions only).** The "Bird illustrations" workflow's `songs` run (manual, about 15 minutes; also the step a push to `staging` runs while `tools/illustrations/STEP` says `songs`) takes the species of the installed library and asks xeno-canto's API v3 for one recording per species (`tools/illustrations/songs.py`), with the owner's `XENO_CANTO_API_KEY` secret. Searches, in order until one gives a usable recording: songs of quality A in Europe, any sound of quality A in Europe, quality B in Europe, quality A anywhere (and the same under xeno-canto's name where its genus differs, for example the jackdaw). Choice, in order: quality; a typical sound (a song, then a plain call, then a flight or alarm call; night-migration calls, begging calls and wing noise last); open licence (CC0/BY/BY-SA) before non-commercial; Western Europe before the rest of Europe; fewest other species in the background; 10–90 s long. At most four searches per species name, about one request per second, busy answers retried with backoff and Retry-After (the same client as the plates). The run keeps the loudest 12 seconds of the recording, normalises its loudness (EBU R128, −16 LUFS), adds short fades and saves a 48 kbit/s mono MP3 (about 70 KB); the full original is deleted straight away. The `save-songs` job commits the clips, the credits manifest and a coverage report to `library-build/songs/`.
- **Installing.** `install.py <build> --extra <demo pack> --songs <songs build>` copies the clips into `app/library/songs/` and adds `song`, `song_credit` ("Recordist, xeno-canto XC123, CC BY-SA 4.0"), `song_url` (the recording's xeno-canto page) and `song_licence_url` to `catalogue.json`. The manifest and coverage report go to `docs/illustrations/`.
- The App copies the bundled clips to Home Assistant's media folder (`/media/mouflon_population/songs/`, App permission `media:rw`). It also keeps one folder per Gallery tile (`songs/tiles/last-bird`, `today-1` … `today-6`) holding a copy of that tile's current song, named after the bird in the App's language, and removes the previous `.mp3` from that folder when the bird changes. It writes nothing else there, reads only its own song files there (to skip unchanged ones) and refuses a tile folder that is a link elsewhere.
- **Tap to listen (0.8.0; owner's decision 2026-11-28: the song plays on the device showing the dashboard).** Lovelace actions cannot be templated, so each tile gets a **fixed folder** whose content follows the tile's bird (above). A drawing's `tap_action` is `navigate` to Home Assistant's own media page for that folder with the built-in **"this device"** player: `/media-browser/browser/` + the URL-encoded `,media-source://media_source/local/mouflon_population/songs/tiles/<tile>` (folder type empty, then the id). One tap on the bird's name there makes the frontend resolve the media source over its signed-in connection and play the signed link in its bottom player, on that phone, tablet or computer, also through Home Assistant Cloud. Leaving the page stops the 12-second clip. A long press opens the details. Options weighed with security: (a) Home Assistant's media page, chosen: built in, no new dependency, nothing public; (b) browser_mod (HACS), refused: a third-party component that can act on every browser showing Home Assistant; (c) our own HTML5 audio card, deferred: one tap less, but a frontend file served publicly from `/local/`, a frontend resource to register, and some mobile browsers may refuse to play after the asynchronous sign-in lookup; it needs a device test and the owner's yes. The App itself never plays anything and gets no new Home Assistant permission. Each bird also carries `song_hint` ("♪ Toucher pour écouter" / "♪ Tap to listen", or "no reference song"), shown under the drawing, and `song_url`.
- **Optional fixed speaker.** `script.mouflon_play_song` (slot 0 = last bird, 1–6 = today's tiles; `docs/home-assistant/scripts.yaml`) plays the species' `song` with `media_player.play_media` on the App's **"Fixed speaker for songs"** option (`song_player`, empty by default, published on the last-bird and species-today sensors) or the script's `player` field. With neither, it shows a notification in the App's language explaining both ways. It is for buttons and automations; the dashboard does not use it. `mouflon_play_last_bird` and `mouflon_play_today` remain as wrappers.
- Playing in the browser itself would need an extra frontend card (for example browser_mod); that needs the owner's yes.

**Carousel card (assessment, pending the owner's yes).** Mushroom has no carousel. The best-maintained candidate found is "Simple Swipe Card" (HACS, active in 2025–2026). The older "swipe-card" is less maintained. A frontend card runs in the browser with the logged-in user's rights, so the security engineer asks to pin a release, read its changelog before each update, and install only from HACS. Until then, six static tiles stand in.

## 8. E-ink demo screen (MOUL-56; reworked in 0.5.0 with MOUL-57)

**Decision (owner, 2026-11-22):** the screen work starts now as a **demo environment**, before any hardware is bought. This lifts the "no screen work before the proof of concept" rule for this preview only. The designer leads the layout.

- **Format:** portrait colour e-ink, device-agnostic. The resolution is a setting (`screen_size`). The default is **480×800**, the most common 7.3-inch six-colour panel in portrait; 1200×1600 (13.3-inch) also works.
- **Layout (0.5.0, after the owner's feedback):** a free, eclectic plate, with no boxes, frames or grid. Since 0.5.3 the paper is an aged taupe and each plate is printed on it (multiply blend) with a soft bleed and an irregular, feathered edge, at varied sizes; faded edges may overlap a little, and a crowded page shrinks a figure rather than leave a bird out. Species without a drawing are a faint sepia pen sketch (outline and a few strokes, no flat fill, black on e-ink), smaller than the plates, sometimes on a pen-drawn twig or tuft. The last bird is the largest figure, near the centre. Placement is seeded by the day, so the page stays stable through the day.
- **Minimal text, in French by default:** tiny handwritten-style names near the birds and a small cartouche (name, scientific name, "entendu à" ("heard at") time, first rarity label, "démo" when relevant). **The camera or source name never appears on the frame** (owner's decision, 2026-11-22); it stays in Home Assistant entities and the bird log.
- **Views (`screen_view`):** `collage` (one page, the default) or `alternate` (the last bird, then today's birds, one page per refresh). Home Assistant gets `image.mouflon_population_screen` (what the frame shows) plus the two single pages.
- **Fonts:** IM Fell English (regular, italic, small caps) and Pinyon Script, all under the SIL Open Font License 1.1, bundled in `app/fonts/` with their licences.
- **E-ink realism:** previews go through a six-colour panel palette with Floyd–Steinberg dithering. On the e-ink version, text and silhouettes use exact palette colours. A taupe cannot be shown directly: plain dithering turns it into blue and black confetti that makes the small names hard to read. The e-ink paper is therefore a fixed, seeded speckle of exact palette colours (white with a little yellow and red, no black), aimed a little lighter than the screen paper (the panel's white is already a dim warm grey). Plates are multiplied onto that speckle, so their own paper vanishes and no patch shows. Refresh is slow: at most every `screen_refresh_minutes` (default 10) and only when something changed. There is no animation.
- **Where to see it:**
  - in Home Assistant, as the image entities above, rendered by the App from its own data (real or demo); the Birds dashboard's **Écran** view (`/birds-dashboard/ecran`) shows the current page alone;
  - in the repository, as `docs/screen-preview/preview.html` (self-contained, with French controls for view, size and normal or e-ink) plus PNGs, rendered from the sample data.
- **Live preview in VS Code (MOUL-57):** the task "Aperçu écran e-ink" (French for "e-ink screen preview") runs `tools/screen_preview/run.sh`. On first run it creates a private Python environment (`.venv-screen`, not committed) and installs Pillow from a hash-pinned lock. It then watches `screen.py`, the fonts and the sample data, and regenerates the preview in a fresh process on every change, so edits by a person or by Claude Code show at once. Microsoft's Live Preview extension shows the page in the side panel and reloads it, from a server bound to 127.0.0.1. The watcher has no server and makes no network call; the only download is the pinned Pillow on first run.

```mermaid
flowchart LR
  data["App data<br/>last bird, today's list, rarity<br/>(real or demo)"] --> render["screen.py<br/>collage, sepia sketches or plates,<br/>cartouche (no source name)"]
  lib[("Library drawings<br/>(demo pack, then full library)")] --> vint["vintage.py<br/>taupe paper, bleed,<br/>organic edge"]
  vint --> render
  fonts[("OFL fonts")] --> render
  render --> png["PNG at screen_size"]
  png --> ha["HA image entities<br/>screen, screen_last_bird, screen_today"]
  png --> eink["E-ink preview<br/>6-colour palette + dithering"]
  eink --> frame["Future frame (MOUL-46)"]
  subgraph dev["Developer computer (MOUL-57)"]
    edit["Edit screen.py, fonts,<br/>sample data"] --> watch["Watcher<br/>tools/screen_preview/run.sh"]
    watch --> preview["docs/screen-preview/<br/>preview.html + PNG"]
    preview --> live["VS Code Live Preview<br/>127.0.0.1, auto-reload"]
  end
```

### 8.0 A separate display device (MOUL-58)

The owner dedicates a second Raspberry Pi, the **screen Pi**, to driving the screen: an ordinary HDMI screen first, the colour e-ink frame later. It is separate from the Home Assistant Pi. The design rules, unchanged since they were set:
- The display device **pulls** the current page; nothing pushes to it. The page is `image.mouflon_population_screen`, which Home Assistant already serves over the home network, behind its own login.
- **Read-only.** The device needs only to read one image, so it uses a dedicated non-administrator Home Assistant user. The App itself opens no port and gains none for this.
- The renderer is device-agnostic: size is a setting, e-ink colours are applied at render time, and the refresh is slow, so a small device can simply fetch a PNG every few minutes.

What is built on it is in §8.2.

### 8.1 Language (0.5.0)

**Decision (owner, 2026-11-22; extended 2026-11-28):** the App's user interface and bird names are bilingual (French by default, English available through the `language` setting). All documentation, the changelog, the App documentation tab, comments, logs and commit messages are in English. Quoted French strings in the docs are UI examples. `language` defaults to `fr`; it selects BirdNET's bird names, and any other choice shows the rest in English. All user-facing text lives in `i18n.py`: entity names, source statuses, rarity labels, confirmation steps and the screen's words. Entity ids are pinned with `default_entity_id` in MQTT discovery (Home Assistant 2025.10 or later), so dashboards and automations keep working whatever the language. Machine states that dashboards test (`provisional`, `confirmed`, `withdrawn`) stay as codes; the dashboard shows French words for them. Logs and developer docs stay in English.

### 8.2 The screen Pi (MOUL-58, version 0.1.0)

**Decision (owner, 2026-11-28):** a small Raspberry Pi (1 GB RAM, 2.4 GHz-only Wi-Fi) becomes the screen Pi. An ordinary HDMI screen is used for testing; the e-ink frame comes later and must plug in without other changes. Owner's guide: [`../install-screen-pi.md`](../install-screen-pi.md). Code: [`screen_pi/`](../../screen_pi/README.md). Threats: [security §4](../security.md#4-screen-pi-moul-58-threat-model-and-review-2026-11-28).

```mermaid
flowchart LR
  subgraph HAPi["Home Assistant Pi (unchanged, no new port)"]
    app["Mouflon Population App<br/>renders the screen page"] -- "MQTT image" --> ha["Home Assistant<br/>image.mouflon_population_screen"]
  end
  subgraph SPi["Screen Pi — Raspberry Pi OS Lite, no desktop"]
    loop["mouflon_screen<br/>(unprivileged user, systemd watchdog)"]
    cred[("Token file<br/>root-only, handed over<br/>as a systemd credential")]
    compose["Fit portrait page<br/>into the screen<br/>taupe paper margins"]
    offline["Offline page<br/>'Écran hors ligne'"]
    backend{{"Display backend"}}
    hdmi["hdmi: Linux framebuffer"]
    eink["e-ink: later plug-in"]
  end
  screen["HDMI screen"]
  cred --> loop
  loop -- "GET state every minute,<br/>GET image when it changed<br/>(home network only,<br/>non-admin user's token)" --> ha
  loop --> compose --> backend
  loop -- "Home Assistant unreachable" --> offline --> backend
  backend --> hdmi --> screen
  backend -.-> eink
```

- **Pull, read-only.** Two `GET` requests through Home Assistant's REST API with a long-lived token of a dedicated **non-administrator** user: `/api/states/<entity>` every `check_seconds` (default 60; the state of an image entity changes whenever the image does) and `/api/image_proxy/<entity>` when the state changed or every `refresh_minutes` (default 5). The token travels only in the `Authorization` header, never in a URL; redirects and environment proxies are refused, so it can never be forwarded elsewhere. The garden App and the Home Assistant Pi are unchanged.
- **Showing it.** Pillow fits the portrait page into the screen, centred, with margins in the App's taupe paper colour, and writes it straight into the Linux framebuffer (16, 24 or 32 bits per pixel). No desktop, no window system, no browser: the program stays under 100 MB of RAM (measured peak about 80 MB with a 1200 × 1600 page on a 1920 × 1080 screen; the service is capped at 300 MB). A frame is redrawn only when it differs from the one on screen, so nothing flickers and there is no animation.
- **Offline.** When Home Assistant fails, the last page stays for `offline_after_minutes` (default 10; at once if nothing was shown yet), then a calm, static page says "Écran hors ligne" (French by default) or "Screen offline" (`language = "en"`), with the reason (no answer, token refused, image missing or not published) and the time it started. Retries back off from 30 seconds to 5 minutes.
- **Display backends.** Each has `size()` and `show(frame)` and is registered by name; `hdmi` and `file` (a PNG, for trying on a computer) exist. The e-ink frame becomes one more backend; for a portrait panel, the page fits without margins.
- **Dependencies.** Python and Pillow from Raspberry Pi OS (`python3`, `python3-pil`), so the system's automatic security updates cover them. Nothing from PyPI; no other library.
- **Operating system.** Raspberry Pi OS Lite **64-bit** (the board supports it); the program also runs on 32-bit. One installer script, run once over SSH, sets up everything below and is safe to run again.
- **Service.** systemd unit `mouflon-screen.service`: dedicated system user without a shell, `Type=notify` with a 120-second watchdog and `Restart=always`; heavily sandboxed (read-only system, no capabilities, only `/dev/fb0` as a device, `IPAddressDeny=any` with only private, link-local and loopback ranges allowed). The token file `/etc/mouflon-screen/token` is root-only (mode 600) and reaches the service through `LoadCredential`. The system's hardware watchdog restarts the Pi if it freezes.
- **SD card.** Logs in RAM (journald `Storage=volatile`), no swap file, and the program writes nothing to disk. A read-only root (overlay) was considered and **not** used: it would undo every automatic security update at each restart. Logs in RAM are the simple, effective part.
- **Network.** nftables drops every inbound connection except SSH (key-only) plus the replies DHCP and mDNS need; SSH can be turned off with `--disable-ssh`. Outbound: Home Assistant on the home network, plus the system's own update and time servers. No cloud, no telemetry.
- **Updates.** `unattended-upgrades` daily for Debian, Debian security and Raspberry Pi archives, with an automatic restart at 04:30 when needed.

## 9. Analytics table (MOUL-51, version 0.3.0)

- A separate SQLite file, `analytics.sqlite`, in the App's data folder, so Home Assistant's backups of the App include it. One row per real detection:
  - time, local date, year, month, BirdNET week;
  - scientific and common name, confidence, source;
  - garden, regional and IUCN rarity;
  - status `confirmed` or `withdrawn`;
  - App and model version.
- Text only, never audio.
- **Kept forever:** the bird log's `log_retention_days` purges only the bird log (used for today's view and garden rarity). It cannot touch this table; a test checks this.
- **Only real detections, with their final status:** test mode and demo mode never write to it (tests check both). A provisional bird is stored only once it is confirmed, or as `withdrawn` (MOUL-53), and withdrawn rows are never counted as confirmed.
- **CSV export on demand:** the `button.mouflon_population_export_analytics` button writes `bird-analytics-<date>.csv` to the App's folder in the media folder (`/media/mouflon_population/exports/`). `sensor.mouflon_population_last_analytics_export` shows the file and row count.
- The schema is ready for later views (species per month or season, first and last date per year, year-over-year). No views are built yet.
- **No off-Pi copy.** A copy to a spreadsheet would be a separate decision with a security review.

## 10. From detection to confirmed bird, and the detection delay (MOUL-53, MOUL-52; version 0.4.0)

**Show the most plausible bird right away (owner's idea, MOUL-53).** A first-time or rare bird no longer waits for confirmation before it appears:

```mermaid
flowchart TB
  win["3-second window<br/>(in memory only)"] --> bn["BirdNET 2.4<br/>+ filters"]
  bn --> q{"0.50 or more, sure (≥ 0.75) and common:<br/>not new or rare for the garden,<br/>not seldom seen in Belgium now?"}
  q -- "yes" --> conf["Confirmed when heard again (0.7.0)<br/>bird log + analytics"]
  q -- "no" --> prov["Shown right away: status 'provisional'<br/>pill 'Confirmation in progress', loading bar<br/>no rarity pills, no notification"]
  prov --> steps["Confirmation checks (0.7.0, §11)<br/>1. confident detection (≥ 0.75)<br/>2. heard again within 15 min<br/>3. Perch agrees on the same window<br/>4. observed in Belgium this week (GBIF)"]
  steps -- "two checks done" --> ok["Status 'confirmed'<br/>rarity pills + rare_bird event<br/>bird log + analytics (confirmed)"]
  steps -- "window ends" --> wd["Status 'withdrawn'<br/>pill 'Not confirmed', removed from today's list<br/>analytics row 'withdrawn' (never counted)"]
  conf --> ha["Home Assistant<br/>last bird, today's list, delay sensor"]
  ok --> ha
  wd --> ha
```

- The last-bird sensor and each provisional item in the `species` list carry:
  - `status` (provisional / confirmed / withdrawn);
  - `confirmation_progress` (0–100);
  - `confirmation_steps` (a list of `{key, name, state, done, note}`, see §11);
  - `minutes_left`.

  Two helper sensors, `sensor.mouflon_population_last_bird_status` and `…_confirmation_progress`, let standard cards show or hide the loading bar.
- The steps are generic. Since 0.7.0 there are four (MOUL-54, MOUL-55): see §11.
- There is no manual confirm or reject button: the bird confirms itself or is withdrawn.

**Detection delay (MOUL-52).** For every detection the App measures:
- **inference:** BirdNET on the window;
- **publish:** handing the result to MQTT;
- **Home Assistant:** until Home Assistant reports the new last-bird state, read back through the Supervisor.

The delay of the camera stream itself cannot be seen from inside the App. It will be measured in the benchmark on the real hardware (MOUL-12), for example by clapping in front of a camera and comparing timestamps.

`sensor.mouflon_population_detection_delay` holds the last value, with the rolling median, the 95th percentile and the breakdown as attributes. The estimate given to the owner, about 3–6 s for a common bird (the 3-second window plus processing), is to be confirmed by that benchmark.

## 11. Confirmation cross-checks: Perch second opinion and Belgian observation statistics (MOUL-54, MOUL-55; version 0.7.0)

Epic MOUL-59. Approved by the owner on 2026-11-22, built in 0.7.0. Design details and the options compared are in an internal work file, not included in this copy.

**Score bands (owner's decision, 2026-11-23, 19:00).** All four limits are App options with French labels.

| BirdNET score | Band | What happens |
|---|---|---|
| < 0.20 (`silent_check_min`) | ignored | dropped by the detector |
| 0.20–0.50 (`min_confidence`) | **silent check** | nothing published; local check first, then Perch (silent priority); published only if "observed locally" **and** Perch's score ≥ 0.70 (`perch_agreement`); then provisional with **3** checks needed (Perch and local already done). Otherwise dropped. Counted in `sensor.mouflon_population_silent_check` (state: rescued today; attributes: rejected, skipped) |
| 0.50–0.75 (`second_opinion_threshold`) | **unsure** | provisional, four checks, two needed |
| ≥ 0.75, common locally this week, not new or rare | **sure and common** | provisional, confirmed when heard again; no Perch call (`common_confirm_twice`, on by default; off = confirmed at once) |
| any, new or rare for the garden, unusual, threatened, or rarely observed locally | **always cross-checked** | provisional, four checks, two needed |

A low (silent-band) repeat never confirms a published bird: only published detections count as "heard again". Test mode logs sure birds at once and its silent checks are counted as skipped (the Belgian statistics do not apply to the foreign test recording).

**Architect's note on the "sure and common" band.** It is now stricter than the unsure band: a 0.60 bird can be confirmed at once by Perch and the local check, while a 0.90 common bird waits for a repeat. This is the owner's choice (it spares the Pi: no Perch call). The `common_confirm_twice` option switches it to "confirmed at once" if the analytics show that single calls of common birds are lost.

**Perch agreement and its score.** Perch's raw outputs (logits) are not probabilities. On the test recording and on noise (measured in CI, workflow "Cross-check data"):
- thousands of classes are above 0 even on pure noise, where the top logit is about 7 (a tawny owl, on white noise);
- birds really present in the recording reach logits of 9 to 13;
- two doubtful BirdNET detections (a cuckoo from Asia and a merlin in a North American recording) get 8.3 and 6.2.

So the App turns a logit into a **Perch score** with `sigmoid(logit − 8)`. Perch agrees at a score of 0.70 or more (`perch_agreement`, in every band), which is a logit of about 8.85.

Earlier rules failed in CI's real-model test and were dropped:
- "score ≥ 0.25 or in Perch's top 3": it agreed on silence;
- a plain sigmoid of the logit: it gave 0.88 for a chickadee on quiet noise;
- zero padding to 5 s: Perch scored 0.82 on an all-zero window.

Now the window is repeated to fill 5 s, digital silence is never sent to Perch, and the real test checks that quiet noise gives "disagree".

On the test recording, this rule makes the silent check right every time: all eight 0.20–0.50 detections of birds really present would be rescued (logits 9.2–12.9), and the two doubtful ones would be dropped. This calibration rests on one recording: redo it with real garden data (analytics table, silent-check counter).

**Perch rate limit.** At most 6 runs in any 60 s; one run at a time. Silent checks run only while fewer than 3 runs happened in the last minute and the 1-minute load is at most 1.0 per core (1.5 for confirmations), so they are skipped first when the Pi is busy.

```mermaid
flowchart TB
  win["3-second window<br/>(local variable, memory only)"] --> bn["BirdNET 2.4"]
  bn -- "< 0.20" --> ign["Ignored"]
  bn -- "0.20-0.50" --> silent["Silent check<br/>local check, then Perch (low priority)"]
  silent -- "observed locally and Perch ≥ 0.70" --> track
  silent -- "otherwise" --> count["Dropped; counter sensor only"]
  bn -- "≥ 0.50" --> route{"Sure (≥ 0.75) and common?"}
  route -- "yes" --> twice["Provisional,<br/>confirmed when heard again"]
  route -- "no" --> track["Confirmation tracker<br/>(4 checks, 2 needed)"]
  gbif[("Bundled GBIF weekly statistics<br/>Belgium, country level")] --> local["Check 4: observed locally<br/>this BirdNET week?"]
  local --> track
  track -- "not yet confirmed" --> perch["Check 3: Perch 2.0 (ONNX)<br/>same window, resampled to 32 kHz,<br/>repeated to fill 5 s"]
  win -. "same object, never copied<br/>or stored" .-> perch
  perch -- "agree / disagree / skipped" --> track
  track -- "two checks done" --> ok["Confirmed"]
  track -- "window ends" --> wd["Withdrawn"]
  win --> drop["Window dropped<br/>after the analysis"]
```

**The rule: two of four checks.**

| Check | Done when | Failed / skipped |
|---|---|---|
| 1. Confident detection | a detection ≥ 0.75 (`rare_min_confidence`) | pending until then |
| 2. Heard again | two detections within the window (15 min) | pending until then |
| 3. Perch agrees | Perch score (`sigmoid(logit − 8)`) ≥ 0.70 (`perch_agreement`; same in the silent check) | failed: Perch hears something else; skipped: off, loading, not enough memory, Pi busy, species unknown to Perch, error |
| 4. Observed locally | ≥ 30 records and ≥ 0.01 % of bird records over the week and its two neighbours, last 10 full years | failed: rarely observed; skipped: no statistics, test mode |

A species seldom observed locally thus needs Perch to agree or to be heard twice. A skipped check never blocks. The progress bar shows `min(done, needed) / needed` (needed is 2, or 3 for a bird rescued by the silent check; 50 % for a sure common bird waiting for its repeat).

**Perch, the model and why.**
- Perch v2 from Google DeepMind, as an ONNX conversion (no-DFT variant, FP32, all 14,795 classes).
- Downloaded from a pinned revision of its Hugging Face repository when the image is built. The model file and its labels are pinned by SHA-256 in `app/models.lock.json`. The Pi never downloads it at runtime.
- Run by ONNX Runtime, already in the image as a BirdNET dependency: no new Python package. The `birdnet` library's Perch needs TensorFlow, which the image must not contain.
- Loads in the background at start-up; 2 threads; one run at a time; at most 6 runs a minute (silent checks last). Skipped when the 1-minute load is above 1.5 per core (1.0 for silent checks), or when free memory is below about 2 × the model file plus 300 MB (retried daily).
- BirdNET and Perch labels are matched by scientific name. `app/crosscheck/perch-aliases.json` maps the few names the two taxonomies spell differently, resolved through GBIF's taxonomy.

**Measured cost** (GitHub runners, workflow "Cross-check data"; Pi figures are estimates until the benchmark on the Pi, MOUL-12):

| Machine | Time per check (2 threads) | Extra memory once loaded |
|---|---|---|
| x86 runner | 0.09 s | +585 MB |
| arm64 runner (Neoverse class) | 0.21 s | +559 MB |
| Newer Raspberry Pi (Cortex-A76 class), estimate | about 0.3–0.5 s | about +0.56 GB |
| Older Raspberry Pi (Cortex-A72 class), estimate | about 0.8–1.2 s | about +0.56 GB |

Perch runs only for birds in confirmation, so the average processor cost stays small. The App's memory with BirdNET 2.4 plus Perch stays within the 1 GB budget of §3.6. On a Pi with little memory, Perch skips itself or can be turned off (`second_opinion: false`).

**Local observation statistics.**
- The workflow "Cross-check data" (`.github/workflows/crosscheck-data.yml`, `tools/crosscheck/crosscheck_data.py`) runs yearly on 15 January (schedules run only from the default branch), on demand, and when its code changes.
- It queries GBIF's public occurrence search API, with no account and no secret. Records kept:
  - Belgium, birds, present, human observations, no geospatial issue;
  - records licensed CC0 1.0 or CC BY 4.0 only;
  - the last ten full years.
- It counts records per species and per BirdNET week, at **country level**: no grid, no coordinates.
- It uploads `belgium-weekly.json`, `perch-aliases.json` and `manifest.json` (filters, every dataset with licence, DOI and citation) for review, and also prints them compressed in the log. A person commits them into `app/crosscheck/`, which the image bundles.
- GBIF's search API cannot filter on validation status. Records come from curated sources: portal records with automatic and manual validation, monitoring schemes, eBird with regional reviewers.

**Home Assistant.** One new entity, `sensor.mouflon_population_silent_check` (see the bands above). Each item of `confirmation_steps` now has:
- `key` (`confident`, `again`, `perch`, `local`);
- `name` (French by default);
- `state` (`done`, `pending`, `failed`, `skipped`);
- `done` (kept for existing cards);
- `note` (why a check failed or was skipped).

The reference dashboard lists the four checks under the loading bar. Demo mode shows them with the real tracker: Perch busy, then agreeing (confirmed) or disagreeing (withdrawn).

## 12. iOS companion app (epic MOUL-63; approved 2026-11-28)

**Status: Sprint 0 closed, architecture approved by the owner on 2026-11-28.** Full decision record: [`ios-companion.md`](ios-companion.md). Threat model: [`../security.md`](../security.md) §3. Work file: [`../work/2026-11-28-ios-companion.md`](../work/2026-11-28-ios-companion.md).

- An owner-only iPhone app (Swift/SwiftUI, TestFlight) that recognises birds on walks, offline, with **BirdNET 3.0** (Apache 2.0, score limits per model) and the **same confirmation rule** as the garden App, and keeps a vintage walk journal.
- **Shared with the Pi:** the bird library, the Belgian GBIF weekly table and Perch aliases (all staying in `app/`), and the confirmation spec in `shared/confirmation/` (thresholds and fixtures), **tested on both sides**: `tests/mouflon/test_shared_spec.py` and `ios/MouflonCore/Tests`.
- **For the shared spec, the Pi's rules became pure functions** with unchanged behaviour: `rarity.confirmation_band` (the bands of §11), `rarity.silent_check_outcome` and `second_opinion.perch_score`.
- **Garden rules unchanged:** the phone's microphone is analysed during a walk only, in memory, and **nothing audio is ever kept**; Cloudflare is used only for the companion's encrypted journal sync.

```mermaid
flowchart LR
  shared[("shared/confirmation<br/>+ app/library, app/crosscheck")] --> pi["Garden App (Pi)<br/>Python"]
  shared --> ios["iOS companion<br/>Swift (MouflonCore)"]
  pi -. "same fixtures" .- ios
  ios -- "journal, encrypted" --> cf["Owner's Cloudflare<br/>(companion only)"]
```

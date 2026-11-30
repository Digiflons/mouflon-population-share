# Screen Pi (MOUL-58)

A small program for a **dedicated display device**: a small Raspberry Pi (1 GB RAM)
that shows the garden App's screen page on an HDMI screen now, and on a colour e-ink
frame later.

It **pulls** `image.mouflon_population_screen` from Home Assistant on the home
network, read-only, with the token of a dedicated non-administrator Home Assistant
user. Nothing is pushed to it, it opens no port, and it talks to nothing but Home
Assistant. No cloud, no telemetry.

- Owner's guide (flash, plug in, token, verify, remove): [`../docs/install-screen-pi.md`](../docs/install-screen-pi.md)
- Design: [architecture §8.2](../docs/architecture/README.md#82-the-screen-pi-moul-58-version-010)
- Threats: [security §4](../docs/security.md#4-screen-pi-moul-58-threat-model-and-review-2026-11-28)

## What is in this folder

| Path | What it is |
|---|---|
| `mouflon_screen/` | The program: settings and token (`config.py`), Home Assistant client (`ha.py`), framing and offline page (`compose.py`, `texts.py`), display backends (`display.py`), refresh loop (`app.py`), systemd notifications (`notify.py`) |
| `run.py` | Entry point used by the service (Python isolated mode) |
| `install.sh` | One-command installer, run once on the Pi: `sudo bash install.sh` |
| `set-token.sh` | Installed as `mouflon-screen-token`: paste or replace the token |
| `check.sh` | Installed as `mouflon-screen-check`: tests the connection once |
| `uninstall.sh` | Removes the program, settings and token |
| `systemd/mouflon-screen.service` | The hardened service (unprivileged user, watchdog, home network only) |
| `config.example.toml` | Every setting, explained |
| `fonts/` | IM Fell English (SIL Open Font License 1.1), for the offline page |

## Display backends

Each backend has `size()` and `show(frame)` and is registered by name in
`display.py`. `hdmi` writes to the Linux framebuffer (16, 24 or 32 bits per pixel);
`file` writes a PNG, to try the program on a computer. The e-ink frame will be one
more backend; the rest of the program does not change.

## Dependencies

Python 3.11 or later and Pillow, both from Raspberry Pi OS (`python3`,
`python3-pil`), so automatic security updates cover them. Nothing comes from PyPI.

## Trying it on a computer

```
printf '%s\n' '<TOKEN>' > token && chmod 600 token
cat > screen.toml <<'EOF'
home_assistant_url = "http://192.168.1.20:8123"
display = "file"
file_output = "screen.png"
token_file = "token"
EOF
python3 screen_pi/run.py --config screen.toml --check
```

Tests: `python -m pytest tests/screen_pi`.

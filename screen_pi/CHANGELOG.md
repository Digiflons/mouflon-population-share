# Changelog — screen Pi

## 0.1.0 (2026-11-28, MOUL-58)

- First version for a dedicated screen Pi: pulls `image.mouflon_population_screen`
  from Home Assistant, read-only, with a dedicated non-administrator user's token.
- Shows it full-screen on an HDMI screen through the Linux framebuffer, portrait page
  fitted into the screen with taupe paper margins; redraws only when it changes.
- Calm offline page, "Écran hors ligne" / "Screen offline" (`language` setting),
  with the reason; automatic retries.
- Display backends `hdmi` and `file`; the e-ink frame will be another backend.
- One-command installer: unprivileged systemd service with watchdog, automatic
  security updates, logs in RAM, key-only SSH, inbound firewall, hardware watchdog.

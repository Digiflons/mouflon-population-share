#!/bin/bash
# Tests the connection to Home Assistant once and says OK or NOT OK, in plain words.
# Installed as /usr/local/sbin/mouflon-screen-check; run with: sudo mouflon-screen-check
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run it with sudo: sudo mouflon-screen-check" >&2; exit 1; }
exec /usr/bin/python3 -I -B /opt/mouflon-screen/run.py \
  --config /etc/mouflon-screen/config.toml --check

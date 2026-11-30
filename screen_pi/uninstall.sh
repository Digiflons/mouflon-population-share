#!/bin/bash
# Removes the screen program, its settings and its token from this Pi.
# Run with: sudo /opt/mouflon-screen/uninstall.sh
# Also revoke the token in Home Assistant (see docs/install-screen-pi.md): deleting
# it here does not stop a copy elsewhere from working.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run it with sudo." >&2; exit 1; }

systemctl disable --now mouflon-screen.service >/dev/null 2>&1 || true
rm -f /etc/systemd/system/mouflon-screen.service
systemctl daemon-reload
shred -u /etc/mouflon-screen/token 2>/dev/null || rm -f /etc/mouflon-screen/token
rm -rf /etc/mouflon-screen
rm -f /usr/local/sbin/mouflon-screen-token /usr/local/sbin/mouflon-screen-check
userdel mouflon-screen 2>/dev/null || true
rm -rf /opt/mouflon-screen
echo "The screen program and its token are removed from this Pi."
echo "Security settings (updates, firewall, key-only SSH) are left in place."

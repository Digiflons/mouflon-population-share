#!/bin/bash
# Saves the Home Assistant token of the screen user. Installed as
# /usr/local/sbin/mouflon-screen-token; run with: sudo mouflon-screen-token
# The token is typed or pasted without being shown, never written to the shell
# history, and stored readable by root only. The service gets it from systemd.

set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run it with sudo: sudo mouflon-screen-token" >&2; exit 1; }

FILE=/etc/mouflon-screen/token
install -d -m 0755 -o root -g root /etc/mouflon-screen

echo "Paste the long-lived token of the screen's Home Assistant user, then press"
echo "Enter. Nothing is shown while you paste; that is normal."
IFS= read -r -s TOKEN
echo
TOKEN="${TOKEN//[[:space:]]/}"
if ! [[ "$TOKEN" =~ ^[A-Za-z0-9_.-]{20,1024}$ ]]; then
  unset TOKEN
  echo "That does not look like a Home Assistant token. Nothing was changed." >&2
  exit 1
fi

umask 077
TMP="$(mktemp "$FILE.XXXXXX")"
printf '%s\n' "$TOKEN" > "$TMP"
unset TOKEN
chown root:root "$TMP"
chmod 0600 "$TMP"
mv -f "$TMP" "$FILE"
echo "Token saved."

if systemctl is-enabled --quiet mouflon-screen.service 2>/dev/null; then
  systemctl restart mouflon-screen.service
fi

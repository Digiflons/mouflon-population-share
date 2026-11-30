#!/bin/bash
# Mouflon Population screen Pi: one-command installer (MOUL-58).
#
# Run once on a fresh Raspberry Pi OS Lite, from the folder that holds this script:
#     sudo bash install.sh
# Running it again updates the program and keeps the settings and the token.
#
# Options:
#     --disable-ssh   turn SSH off at the end (you then need a keyboard to log in)
#     --new-token     ask for the Home Assistant token again
#
# What it does: installs the program in /opt/mouflon-screen, runs it as an
# unprivileged user under systemd with a watchdog, turns on automatic security
# updates, keeps logs in RAM to spare the SD card, sets SSH to key-only, blocks
# every inbound connection except SSH, and hides the text console on the HDMI
# screen. It never prints or logs the token.

set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX=/opt/mouflon-screen
ETC=/etc/mouflon-screen
SERVICE_USER=mouflon-screen
DISABLE_SSH=0
NEW_TOKEN=0

for arg in "$@"; do
  case "$arg" in
    --disable-ssh) DISABLE_SSH=1 ;;
    --new-token) NEW_TOKEN=1 ;;
    *) echo "Unknown option: $arg" >&2; exit 64 ;;
  esac
done

say() { printf '\n== %s\n' "$*"; }
fail() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "run it with sudo: sudo bash install.sh"
[ -f "$SRC/mouflon_screen/__main__.py" ] || fail "run it from the screen_pi folder"
grep -qi 'debian\|raspbian' /etc/os-release || fail "this is not Raspberry Pi OS"

# Key-only SSH must not lock the owner out: insist on a key before turning
# passwords off.
ADMIN="${SUDO_USER:-}"
if [ "$DISABLE_SSH" -eq 0 ]; then
  HOME_DIR="$(getent passwd "$ADMIN" | cut -d: -f6 || true)"
  if [ -z "$ADMIN" ] || [ ! -s "$HOME_DIR/.ssh/authorized_keys" ]; then
    fail "no SSH key found for '$ADMIN'. Re-flash the card with Raspberry Pi \
Imager and choose 'Allow public-key authentication only' (see the guide), or run \
with --disable-ssh."
  fi
fi

say "Installing the system packages (Python, Pillow, updates, firewall)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q --no-install-recommends \
  python3 python3-pil unattended-upgrades nftables

say "Installing the program in $PREFIX"
install -d -m 0755 -o root -g root "$PREFIX" "$PREFIX/mouflon_screen" "$PREFIX/fonts"
install -m 0644 -o root -g root "$SRC"/mouflon_screen/*.py "$PREFIX/mouflon_screen/"
install -m 0644 -o root -g root "$SRC"/fonts/* "$PREFIX/fonts/"
install -m 0644 -o root -g root "$SRC/README.md" "$SRC/config.example.toml" \
  "$SRC/run.py" "$PREFIX/"
install -m 0755 -o root -g root "$SRC/set-token.sh" /usr/local/sbin/mouflon-screen-token
install -m 0755 -o root -g root "$SRC/check.sh" /usr/local/sbin/mouflon-screen-check
install -m 0755 -o root -g root "$SRC/uninstall.sh" "$PREFIX/uninstall.sh"

say "Creating the unprivileged user '$SERVICE_USER'"
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --no-create-home --home-dir /nonexistent \
    --shell /usr/sbin/nologin "$SERVICE_USER"
fi
usermod -a -G video "$SERVICE_USER"

say "Settings"
install -d -m 0755 -o root -g root "$ETC"
if [ ! -f "$ETC/config.toml" ]; then
  echo "Home Assistant's address on your home network, for example"
  echo "http://192.168.1.20:8123 or http://homeassistant.local:8123"
  read -r -p "Address [http://homeassistant.local:8123]: " HA_URL
  HA_URL="${HA_URL:-http://homeassistant.local:8123}"
  HA_URL="${HA_URL%/}"
  [[ "$HA_URL" =~ ^https?://[A-Za-z0-9.:-]+$ ]] || \
    fail "that address does not look like http://<address>:8123"
  read -r -p "Language of the offline page, fr or en [fr]: " LANGUAGE
  LANGUAGE="${LANGUAGE:-fr}"
  case "$LANGUAGE" in fr|en) ;; *) LANGUAGE=fr ;; esac
  sed -e "s#^home_assistant_url = .*#home_assistant_url = \"$HA_URL\"#" \
      -e "s#^language = .*#language = \"$LANGUAGE\"#" \
      "$SRC/config.example.toml" > "$ETC/config.toml"
  chmod 0644 "$ETC/config.toml"
else
  echo "Keeping $ETC/config.toml"
fi
if [ ! -s "$ETC/token" ] || [ "$NEW_TOKEN" -eq 1 ]; then
  /usr/local/sbin/mouflon-screen-token
else
  echo "Keeping the existing token"
fi

say "Logs in RAM, no swap file (spares the SD card)"
install -d -m 0755 /etc/systemd/journald.conf.d
cat > /etc/systemd/journald.conf.d/50-mouflon-screen.conf <<'EOF'
[Journal]
Storage=volatile
RuntimeMaxUse=16M
EOF
if systemctl list-unit-files dphys-swapfile.service >/dev/null 2>&1; then
  systemctl disable --now dphys-swapfile.service >/dev/null 2>&1 || true
fi
rm -rf /var/log/journal

say "Automatic security updates (reboots at 04:30 only when an update needs it)"
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
EOF
cat > /etc/apt/apt.conf.d/52mouflon-screen <<'EOF'
Unattended-Upgrade::Origins-Pattern {
  "origin=Debian,codename=${distro_codename}-security,label=Debian-Security";
  "origin=Debian,codename=${distro_codename},label=Debian";
  "origin=Raspberry Pi Foundation,codename=${distro_codename},label=Raspberry Pi Foundation";
};
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:30";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
EOF
systemctl enable --now apt-daily.timer apt-daily-upgrade.timer >/dev/null

say "Firewall: nothing may connect to this Pi except SSH"
SSH_RULE='tcp dport 22 accept'
[ "$DISABLE_SSH" -eq 1 ] && SSH_RULE='# SSH disabled'
[ -f /etc/nftables.conf ] && [ ! -f /etc/nftables.conf.before-mouflon ] && \
  cp /etc/nftables.conf /etc/nftables.conf.before-mouflon
cat > /etc/nftables.conf <<EOF
#!/usr/sbin/nft -f
# Mouflon Population screen Pi: no inbound connections except SSH.
flush ruleset
table inet filter {
  chain input {
    type filter hook input priority 0; policy drop;
    iif lo accept
    ct state established,related accept
    ct state invalid drop
    meta l4proto { icmp, ipv6-icmp } accept
    udp sport 67 udp dport 68 accept
    udp dport 546 accept
    udp dport 5353 ip daddr 224.0.0.251 accept
    udp dport 5353 ip6 daddr ff02::fb accept
    $SSH_RULE
  }
  chain forward {
    type filter hook forward priority 0; policy drop;
  }
  chain output {
    type filter hook output priority 0; policy accept;
  }
}
EOF
nft -c -f /etc/nftables.conf
systemctl enable nftables.service >/dev/null
systemctl restart nftables.service

say "SSH"
if [ "$DISABLE_SSH" -eq 1 ]; then
  echo "SSH will be turned off at the end."
else
  install -d -m 0755 /etc/ssh/sshd_config.d
  cat > /etc/ssh/sshd_config.d/10-mouflon-screen.conf <<'EOF'
# Key-only SSH (Mouflon Population screen Pi).
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
PermitEmptyPasswords no
X11Forwarding no
AllowTcpForwarding no
EOF
  sshd -t
  systemctl reload ssh.service 2>/dev/null || systemctl reload sshd.service || true
fi

say "Turning off what the screen does not need (Bluetooth, the login prompt on HDMI)"
for unit in bluetooth.service hciuart.service getty@tty1.service; do
  systemctl disable --now "$unit" >/dev/null 2>&1 || true
done
CMDLINE=/boot/firmware/cmdline.txt
[ -f "$CMDLINE" ] || CMDLINE=/boot/cmdline.txt
if [ -f "$CMDLINE" ]; then
  [ -f "$CMDLINE.before-mouflon" ] || cp "$CMDLINE" "$CMDLINE.before-mouflon"
  line="$(head -n1 "$CMDLINE")"
  line="${line//console=tty1/console=tty3}"
  for word in quiet loglevel=3 logo.nologo consoleblank=0 vt.global_cursor_default=0; do
    case " $line " in *" $word "*) ;; *) line="$line $word" ;; esac
  done
  printf '%s\n' "$line" > "$CMDLINE"
fi

say "Hardware watchdog: the Pi restarts itself if it ever freezes"
install -d -m 0755 /etc/systemd/system.conf.d
cat > /etc/systemd/system.conf.d/50-mouflon-screen-watchdog.conf <<'EOF'
[Manager]
RuntimeWatchdogSec=14s
RebootWatchdogSec=2min
EOF

say "Starting the screen service"
install -m 0644 -o root -g root "$SRC/systemd/mouflon-screen.service" \
  /etc/systemd/system/mouflon-screen.service
systemctl daemon-reload
systemctl enable mouflon-screen.service >/dev/null
systemctl restart mouflon-screen.service

say "Checking the connection to Home Assistant"
/usr/local/sbin/mouflon-screen-check || true

if [ "$DISABLE_SSH" -eq 1 ]; then
  systemctl disable --now ssh.service >/dev/null 2>&1 || true
  echo "SSH is now off."
fi

say "Done. Restart once to apply everything: sudo reboot"

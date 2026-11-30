"""Guards on the screen Pi's setup files: hardening that must not silently go away."""

import ast
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT / "screen_pi"
UNIT = (SCREEN / "systemd" / "mouflon-screen.service").read_text()
INSTALL = (SCREEN / "install.sh").read_text()
SCRIPTS = ["install.sh", "set-token.sh", "check.sh", "uninstall.sh"]


def unit_values(key):
    return [
        line.split("=", 1)[1]
        for line in UNIT.splitlines()
        if line.startswith(key + "=")
    ]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("User", "mouflon-screen"),
        ("Type", "notify"),
        ("Restart", "always"),
        ("WatchdogSec", "120"),
        ("NoNewPrivileges", "yes"),
        ("CapabilityBoundingSet", ""),
        ("ProtectSystem", "strict"),
        ("ProtectHome", "yes"),
        ("PrivateTmp", "yes"),
        ("DevicePolicy", "closed"),
        ("DeviceAllow", "/dev/fb0 rw"),
        ("IPAddressDeny", "any"),
        ("LoadCredential", "ha_token:/etc/mouflon-screen/token"),
    ],
)
def test_service_hardening(key, value):
    assert value in unit_values(key)


def test_service_reaches_the_home_network_only():
    (allowed,) = unit_values("IPAddressAllow")
    assert set(allowed.split()) == {
        "localhost",
        "link-local",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "fc00::/7",
    }


def test_service_runs_python_isolated_without_root():
    (command,) = unit_values("ExecStart")
    assert command.startswith("/usr/bin/python3 -I")
    assert "User=root" not in UNIT
    assert "AmbientCapabilities=" in UNIT


@pytest.mark.parametrize("script", SCRIPTS)
def test_scripts_parse_and_are_strict(script):
    text = (SCREEN / script).read_text()
    assert text.startswith("#!/bin/bash\n")
    assert "set -euo pipefail" in text
    subprocess.run(["bash", "-n", str(SCREEN / script)], check=True)


def test_installer_protects_the_pi():
    for needed in [
        "Storage=volatile",  # logs in RAM
        'Unattended-Upgrade "1"',  # automatic updates
        "label=Debian-Security",
        "policy drop",  # firewall: nothing inbound
        "PasswordAuthentication no",  # key-only SSH
        "PermitRootLogin no",
        "authorized_keys",  # refuses to lock the owner out
        "RuntimeWatchdogSec",  # hardware watchdog
        "python3-pil",  # Pillow from the OS, updated with it
    ]:
        assert needed in INSTALL, needed
    assert "pip install" not in INSTALL
    assert "curl" not in INSTALL
    assert "wget" not in INSTALL


def test_token_is_never_echoed():
    token_script = (SCREEN / "set-token.sh").read_text()
    assert "read -r -s TOKEN" in token_script
    assert "umask 077" in token_script
    assert "chmod 0600" in token_script
    for script in SCRIPTS:
        text = (SCREEN / script).read_text()
        assert not re.search(r"echo[^\n]*\$\{?TOKEN", text), script
        assert "set -x" not in text


def test_program_uses_only_the_standard_library_and_pillow():
    import sys

    allowed = set(sys.stdlib_module_names) | {"PIL", "mouflon_screen"}
    for path in (SCREEN / "mouflon_screen").glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            for name in names:
                assert name.split(".")[0] in allowed, f"{path.name}: {name}"


def test_program_never_writes_except_through_a_display():
    for path in (SCREEN / "mouflon_screen").glob("*.py"):
        if path.name == "display.py":
            continue
        text = path.read_text()
        assert ".save(" not in text, path.name
        assert "write_bytes" not in text, path.name
        assert '"w' not in text, path.name


def test_generic_descriptions_only():
    """Rule 10: no board model or brand names in the screen Pi's files."""
    forbidden = re.compile(r"\b(Pi\s?[345]|Model\s?B|Zero\s?2|3B\+?)\b")
    for path in SCREEN.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".sh", ".md", ".toml", ".service"}:
            assert not forbidden.search(path.read_text()), path.name

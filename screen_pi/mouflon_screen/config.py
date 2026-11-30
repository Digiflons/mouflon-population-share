"""Settings and the Home Assistant token.

The settings file holds no secret. The token lives in its own file, readable only
by its owner; under systemd it is handed to the service as a credential
(``LoadCredential``), so the service user never needs read access to /etc.
"""

from __future__ import annotations

import ipaddress
import os
import re
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_ENTITY = "image.mouflon_population_screen"
DEFAULT_TOKEN_FILE = "/etc/mouflon-screen/token"
CREDENTIAL_NAME = "ha_token"
LANGUAGES = ("fr", "en")

ENTITY_RE = re.compile(r"^image\.[a-z0-9_]{1,128}$")
# Long-lived tokens are JWTs: base64url segments separated by dots.
TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-.]{20,1024}$")


class ConfigError(Exception):
    """A setting or the token file is wrong. The message never contains the token."""


@dataclass(frozen=True)
class Config:
    home_assistant_url: str
    entity_id: str = DEFAULT_ENTITY
    language: str = "fr"
    check_seconds: int = 60
    refresh_minutes: int = 5
    offline_after_minutes: int = 10
    display: str = "hdmi"
    framebuffer: str = "/dev/fb0"
    file_output: str = ""
    file_size: tuple[int, int] = (800, 480)
    token_file: str = DEFAULT_TOKEN_FILE
    ca_file: str = ""
    extra: dict = field(default_factory=dict)


_KNOWN = {
    "home_assistant_url",
    "entity_id",
    "language",
    "check_seconds",
    "refresh_minutes",
    "offline_after_minutes",
    "display",
    "framebuffer",
    "file_output",
    "file_size",
    "token_file",
    "ca_file",
}


def check_url(url: str) -> str:
    """Accepts only a plain http(s) address on the home network, without a path."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        raise ConfigError("home_assistant_url must start with http:// or https://")
    if not parts.hostname:
        raise ConfigError("home_assistant_url has no host name")
    if parts.username or parts.password:
        raise ConfigError("home_assistant_url must not contain a user name or password")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ConfigError("home_assistant_url must not contain a path or query")
    try:
        address = ipaddress.ip_address(parts.hostname)
    except ValueError:
        address = None
    if address is not None and not (
        address.is_private or address.is_loopback or address.is_link_local
    ):
        raise ConfigError("home_assistant_url must be an address on the home network")
    return f"{parts.scheme}://{parts.netloc}"


def _positive_int(raw: dict, key: str, default: int, minimum: int) -> int:
    value = raw.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ConfigError(f"{key} must be a whole number of at least {minimum}")
    return value


def parse(raw: dict) -> Config:
    unknown = sorted(set(raw) - _KNOWN)
    if unknown:
        raise ConfigError(f"unknown setting(s): {', '.join(unknown)}")
    if "home_assistant_url" not in raw:
        raise ConfigError("home_assistant_url is required")
    entity = raw.get("entity_id", DEFAULT_ENTITY)
    if not isinstance(entity, str) or not ENTITY_RE.match(entity):
        raise ConfigError("entity_id must look like image.something")
    language = raw.get("language", "fr")
    if language not in LANGUAGES:
        raise ConfigError("language must be fr or en")
    display = raw.get("display", "hdmi")
    if not isinstance(display, str) or not display:
        raise ConfigError("display must name a display backend")
    size = raw.get("file_size", [800, 480])
    if (
        not isinstance(size, list | tuple)
        or len(size) != 2
        or not all(isinstance(v, int) and 16 <= v <= 8192 for v in size)
    ):
        raise ConfigError("file_size must be [width, height]")
    for key in ("framebuffer", "file_output", "token_file", "ca_file"):
        if not isinstance(raw.get(key, ""), str):
            raise ConfigError(f"{key} must be text")
    return Config(
        home_assistant_url=check_url(str(raw["home_assistant_url"])),
        entity_id=entity,
        language=language,
        check_seconds=_positive_int(raw, "check_seconds", 60, 15),
        refresh_minutes=_positive_int(raw, "refresh_minutes", 5, 1),
        offline_after_minutes=_positive_int(raw, "offline_after_minutes", 10, 0),
        display=display,
        framebuffer=raw.get("framebuffer", "/dev/fb0"),
        file_output=raw.get("file_output", ""),
        file_size=(size[0], size[1]),
        token_file=raw.get("token_file", DEFAULT_TOKEN_FILE),
        ca_file=raw.get("ca_file", ""),
    )


def load(path: str | Path) -> Config:
    try:
        with open(path, "rb") as handle:
            raw = tomllib.load(handle)
    except FileNotFoundError as error:
        raise ConfigError(f"settings file not found: {path}") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"settings file is not valid TOML: {error}") from error
    return parse(raw)


def token_path(config: Config, environ: dict | None = None) -> Path:
    """The systemd credential when the service runs, otherwise the token file."""
    env = os.environ if environ is None else environ
    credentials = env.get("CREDENTIALS_DIRECTORY")
    if credentials:
        candidate = Path(credentials) / CREDENTIAL_NAME
        if candidate.exists():
            return candidate
    return Path(config.token_file)


def read_token(path: Path) -> str:
    """Reads the token, refusing a file that others than its owner could read."""
    try:
        info = path.stat()
    except FileNotFoundError as error:
        raise ConfigError(f"token file not found: {path}") from error
    if not stat.S_ISREG(info.st_mode):
        raise ConfigError(f"token file is not a regular file: {path}")
    # systemd hands credentials over as mode 0440 (root:service group) inside a
    # private directory only the service can enter, so only "other" access is refused.
    if info.st_mode & 0o007:
        raise ConfigError(
            f"token file {path} can be read by any user; allowed modes are 600 or 440"
        )
    if info.st_size > 4096:
        raise ConfigError(f"token file {path} is too large to be a token")
    token = path.read_text(encoding="ascii", errors="replace").strip()
    if not TOKEN_RE.match(token):
        raise ConfigError(
            f"token file {path} does not hold a Home Assistant long-lived token"
        )
    return token

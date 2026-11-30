import os

import pytest
from mouflon_screen import config

from .conftest import TOKEN


def test_defaults_point_at_the_screen_image():
    cfg = config.parse({"home_assistant_url": "http://192.168.1.20:8123/"})
    assert cfg.home_assistant_url == "http://192.168.1.20:8123"
    assert cfg.entity_id == "image.mouflon_population_screen"
    assert cfg.language == "fr"
    assert cfg.display == "hdmi"


@pytest.mark.parametrize(
    "url",
    [
        "ftp://192.168.1.20",
        "http://user:pass@192.168.1.20:8123",
        "http://192.168.1.20:8123/api",
        "http://192.168.1.20:8123?x=1",
        "http://8.8.8.8:8123",
        "http://",
    ],
)
def test_refuses_unsafe_or_public_addresses(url):
    with pytest.raises(config.ConfigError):
        config.parse({"home_assistant_url": url})


def test_accepts_local_names_and_link_local():
    for url in ("http://homeassistant.local:8123", "https://[fe80::1]:8123"):
        config.parse({"home_assistant_url": url})


@pytest.mark.parametrize(
    "raw",
    [
        {},
        {"entity_id": "sensor.x"},
        {"entity_id": "image.x/../../api"},
        {"language": "de"},
        {"check_seconds": 1},
        {"refresh_minutes": True},
        {"surprise": 1},
        {"file_size": [1]},
        {"token": "should never be a setting"},
    ],
)
def test_refuses_bad_settings(raw):
    if raw:
        raw = {"home_assistant_url": "http://10.0.0.2:8123", **raw}
    with pytest.raises(config.ConfigError):
        config.parse(raw)


def test_loads_toml(tmp_path):
    path = tmp_path / "c.toml"
    path.write_text('home_assistant_url = "http://10.0.0.2:8123"\nlanguage = "en"\n')
    assert config.load(path).language == "en"
    path.write_text("not = [toml")
    with pytest.raises(config.ConfigError):
        config.load(path)


def test_token_file_must_be_private(tmp_path):
    path = tmp_path / "token"
    path.write_text(TOKEN + "\n")
    os.chmod(path, 0o644)
    with pytest.raises(config.ConfigError) as error:
        config.read_token(path)
    assert TOKEN not in str(error.value)
    os.chmod(path, 0o600)
    assert config.read_token(path) == TOKEN
    # systemd's LoadCredential hands the token over as 0440 (root:service group).
    os.chmod(path, 0o440)
    assert config.read_token(path) == TOKEN


@pytest.mark.parametrize("content", ["", "short", "has space in it but long enough"])
def test_token_file_must_hold_a_token(tmp_path, content):
    path = tmp_path / "token"
    path.write_text(content)
    os.chmod(path, 0o600)
    with pytest.raises(config.ConfigError) as error:
        config.read_token(path)
    if content:
        assert content not in str(error.value)


def test_systemd_credential_wins(tmp_path):
    cfg = config.parse({"home_assistant_url": "http://10.0.0.2:8123"})
    (tmp_path / "ha_token").write_text(TOKEN)
    env = {"CREDENTIALS_DIRECTORY": str(tmp_path)}
    assert config.token_path(cfg, env) == tmp_path / "ha_token"
    assert str(config.token_path(cfg, {})) == "/etc/mouflon-screen/token"


def test_example_settings_are_valid():
    from pathlib import Path

    example = Path(__file__).resolve().parents[2] / "screen_pi" / "config.example.toml"
    cfg = config.load(example)
    assert cfg.entity_id == config.DEFAULT_ENTITY

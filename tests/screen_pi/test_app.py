import logging
import socket
import threading
from datetime import datetime

from mouflon_screen import __main__ as cli
from mouflon_screen import app, compose, ha
from mouflon_screen.config import parse
from mouflon_screen.display import Display
from mouflon_screen.notify import Notifier

from .conftest import ENTITY, TOKEN, png


class Recorder(Display):
    def __init__(self, size=(800, 480)):
        self._size = size
        self.frames = []

    def size(self):
        return self._size

    def show(self, frame):
        self.frames.append(frame.copy())


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make(fake, **settings):
    cfg = parse({"home_assistant_url": fake.url, **settings})
    clock = Clock()
    screen = Recorder()
    loop = app.ScreenLoop(
        cfg,
        ha.HomeAssistant(fake.url, TOKEN, ENTITY, timeout=5),
        screen,
        clock=clock,
        now=lambda: datetime(2026, 11, 28, 7, 42),
    )
    return loop, screen, clock


def image_requests(fake):
    return sum(1 for path, _ in fake.requests if "image_proxy" in path)


def test_first_step_shows_the_image(fake_ha):
    loop, screen, _ = make(fake_ha)
    assert loop.step() == 60
    assert loop.showing == "image"
    assert screen.frames[0].size == (800, 480)
    assert screen.frames[0].getpixel((400, 240)) == (30, 90, 60)


def test_image_is_fetched_only_when_the_entity_changes_or_is_due(fake_ha):
    loop, screen, clock = make(fake_ha, refresh_minutes=5)
    loop.step()
    clock.t += 60
    loop.step()
    assert image_requests(fake_ha) == 1
    fake_ha.state = "2026-11-28T08:10:00+00:00"
    fake_ha.image = png(colour=(200, 10, 10))
    clock.t += 60
    loop.step()
    assert image_requests(fake_ha) == 2
    assert len(screen.frames) == 2
    clock.t += 5 * 60
    loop.step()
    assert image_requests(fake_ha) == 3
    assert len(screen.frames) == 2  # same picture: no redraw, no flicker


def test_offline_page_at_once_when_nothing_was_ever_shown(fake_ha):
    fake_ha.status = 500
    loop, screen, _ = make(fake_ha, language="en")
    assert loop.step() == app.FIRST_RETRY
    assert loop.showing == "offline"
    expected = compose.offline_page((800, 480), "en", "unreachable", "07:42")
    assert screen.frames[-1].tobytes() == expected.tobytes()


def test_last_image_kept_during_the_grace_period_then_offline(fake_ha):
    loop, screen, clock = make(fake_ha, offline_after_minutes=10)
    loop.step()
    fake_ha.status = 500
    waits = []
    for _ in range(4):
        clock.t += 120
        waits.append(loop.step())
    assert loop.showing == "image"
    assert waits == [30, 60, 120, 240]
    clock.t += 300
    waits.append(loop.step())
    assert loop.showing == "offline"
    clock.t += 300
    waits.append(loop.step())
    assert waits[-2:] == [300, 300]
    assert len(screen.frames) == 2  # offline page drawn once, not at every retry
    fake_ha.status = 200
    clock.t += 300
    assert loop.step() == 60
    assert loop.showing == "image"


def test_refused_token_says_so(fake_ha):
    fake_ha.status = 401
    loop, screen, _ = make(fake_ha)
    loop.step()
    expected = compose.offline_page((800, 480), "fr", "unauthorized", "07:42")
    assert screen.frames[-1].tobytes() == expected.tobytes()


def test_token_never_logged(fake_ha, caplog):
    fake_ha.status = 401
    caplog.set_level(logging.DEBUG)
    loop, _, _ = make(fake_ha)
    loop.step()
    handler = logging.StreamHandler()
    handler.addFilter(cli.RedactToken(TOKEN))
    record = logging.LogRecord("x", logging.INFO, "", 0, "oops %s", (TOKEN,), None)
    handler.filter(record)
    assert TOKEN not in record.getMessage()
    assert TOKEN not in caplog.text


def test_run_notifies_systemd_and_stops(fake_ha, tmp_path):
    path = str(tmp_path / "notify")
    server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    server.bind(path)
    server.settimeout(5)
    cfg = parse({"home_assistant_url": fake_ha.url})
    notifier = Notifier({"NOTIFY_SOCKET": path, "WATCHDOG_USEC": "120000000"})
    assert notifier.watchdog_seconds == 120
    loop = app.ScreenLoop(
        cfg,
        ha.HomeAssistant(fake_ha.url, TOKEN, ENTITY, timeout=5),
        Recorder(),
        notifier=notifier,
    )
    stop = threading.Event()
    thread = threading.Thread(target=loop.run, args=(stop,))
    thread.start()
    messages = {server.recv(256).decode() for _ in range(3)}
    stop.set()
    thread.join(5)
    server.close()
    assert not thread.is_alive()
    assert "READY=1" in messages
    assert "WATCHDOG=1" in messages


def test_check_command(fake_ha, tmp_path, capsys):
    token = tmp_path / "token"
    token.write_text(TOKEN)
    token.chmod(0o600)
    settings = tmp_path / "c.toml"
    settings.write_text(
        f'home_assistant_url = "{fake_ha.url}"\ntoken_file = "{token}"\n'
    )
    assert cli.main(["--config", str(settings), "--check"]) == 0
    assert "OK" in capsys.readouterr().out
    fake_ha.status = 401
    assert cli.main(["--config", str(settings), "--check"]) == 1
    out = capsys.readouterr().out
    assert "NOT OK" in out
    assert TOKEN not in out


def test_bad_settings_exit_cleanly(tmp_path):
    assert cli.main(["--config", str(tmp_path / "missing.toml"), "--check"]) == 2

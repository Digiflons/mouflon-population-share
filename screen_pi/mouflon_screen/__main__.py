"""Command line: run the screen, or check the connection once.

python3 -m mouflon_screen --config /etc/mouflon-screen/config.toml
python3 -m mouflon_screen --config /etc/mouflon-screen/config.toml --check
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading

from . import __version__, compose
from . import config as settings
from .app import ScreenLoop
from .display import DisplayError, create
from .ha import FetchError, HomeAssistant, build_opener
from .notify import Notifier

log = logging.getLogger("mouflon_screen")


class RedactToken(logging.Filter):
    """Belt and braces: the token is never logged, even by mistake."""

    def __init__(self, token: str) -> None:
        super().__init__()
        self._token = token

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if self._token and self._token in message:
            record.msg = message.replace(self._token, "[token]")
            record.args = ()
        return True


def _check(ha: HomeAssistant) -> int:
    try:
        state = ha.state()
        image = compose.decode(ha.image())
    except FetchError as error:
        print(f"NOT OK: {error}")
        return 1
    print(
        f"OK: Home Assistant answered; screen image {image.width}x{image.height}, "
        f"last changed {state}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mouflon_screen")
    parser.add_argument("--config", default="/etc/mouflon-screen/config.toml")
    parser.add_argument("--check", action="store_true", help="test the connection once")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        config = settings.load(args.config)
        token = settings.read_token(settings.token_path(config))
    except settings.ConfigError as error:
        log.error("%s", error)
        return 2
    redact = RedactToken(token)
    for handler in logging.getLogger().handlers:
        handler.addFilter(redact)

    ha = HomeAssistant(
        config.home_assistant_url,
        token,
        config.entity_id,
        opener=build_opener(config.ca_file),
    )
    if args.check:
        return _check(ha)

    try:
        display = create(config)
    except DisplayError as error:
        log.error("%s", error)
        return 3
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    log.info(
        "screen %s: %s on %s, display %s %dx%d",
        __version__,
        config.entity_id,
        config.home_assistant_url,
        config.display,
        *display.size(),
    )
    try:
        ScreenLoop(config, ha, display, notifier=Notifier()).run(stop)
    finally:
        display.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

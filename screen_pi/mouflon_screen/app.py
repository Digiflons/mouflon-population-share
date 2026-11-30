"""The refresh loop: check the entity, fetch the image when it changed, show it.

- Checks the entity every ``check_seconds`` (a small JSON answer).
- Fetches the image when the entity changed, or every ``refresh_minutes`` anyway.
- Redraws only when the frame differs, so nothing flickers and e-ink is spared.
- When Home Assistant fails, keeps the last image for ``offline_after_minutes``,
  then shows the offline page, and retries with a growing pause (30 s to 5 min).
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime
from typing import TYPE_CHECKING

from . import compose
from .ha import FetchError, HomeAssistant
from .notify import Notifier

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable

    from PIL import Image

    from .config import Config
    from .display import Display

log = logging.getLogger("mouflon_screen")

FIRST_RETRY = 30.0
LONGEST_RETRY = 300.0


class ScreenLoop:
    def __init__(
        self,
        config: Config,
        home_assistant: HomeAssistant,
        display: Display,
        *,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = datetime.now,
        notifier: Notifier | None = None,
    ) -> None:
        self._config = config
        self._ha = home_assistant
        self._display = display
        self._clock = clock
        self._now = now
        self._notifier = notifier or Notifier({})
        self._last_state: str | None = None
        self._last_fetch: float | None = None
        self._last_frame: str | None = None
        self._showing: str | None = None  # "image" or "offline"
        self._failing_since: float | None = None
        self._failing_since_text = ""
        self._retry = 0.0

    @property
    def showing(self) -> str | None:
        return self._showing

    def _show(self, frame: Image.Image, kind: str) -> None:
        digest = hashlib.sha256(frame.tobytes()).hexdigest()
        if digest == self._last_frame:
            return
        self._display.show(frame)
        self._last_frame = digest
        self._showing = kind

    def step(self) -> float:
        """One check. Returns the number of seconds to wait before the next one."""
        start = self._clock()
        try:
            state = self._ha.state()
            due = (
                state != self._last_state
                or self._last_fetch is None
                or start - self._last_fetch >= self._config.refresh_minutes * 60
            )
            if due:
                image = compose.decode(self._ha.image())
                self._show(compose.fit(image, self._display.size()), "image")
                self._last_state = state
                self._last_fetch = start
                self._notifier.status(f"showing the image of {state}")
                if self._failing_since is not None:
                    log.info("Home Assistant is back; image shown")
            self._failing_since = None
            self._retry = 0.0
            return float(self._config.check_seconds)
        except FetchError as error:
            return self._failed(error, start)

    def _failed(self, error: FetchError, start: float) -> float:
        log.warning("%s", error)
        if self._failing_since is None:
            self._failing_since = start
            self._failing_since_text = self._now().strftime("%H:%M")
        grace = self._config.offline_after_minutes * 60
        if self._showing != "image" or start - self._failing_since >= grace:
            page = compose.offline_page(
                self._display.size(),
                self._config.language,
                error.reason,
                self._failing_since_text,
            )
            self._show(page, "offline")
            self._notifier.status(f"offline: {error.reason}")
        self._retry = min(max(self._retry * 2, FIRST_RETRY), LONGEST_RETRY)
        return self._retry

    def run(self, stop: threading.Event) -> None:
        self._notifier.ready()
        beat = self._notifier.watchdog_seconds / 2 or 30.0
        while not stop.is_set():
            wait = self.step()
            self._notifier.alive()
            deadline = self._clock() + wait
            while not stop.is_set():
                remaining = deadline - self._clock()
                if remaining <= 0:
                    break
                stop.wait(min(remaining, beat))
                self._notifier.alive()

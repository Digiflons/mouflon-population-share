"""Read-only access to one image entity in Home Assistant.

Two GET requests only: the entity's state (it changes whenever the image changes)
and the image itself through Home Assistant's image proxy. The token goes in the
Authorization header, never in a URL. Redirects are refused, so the header can never
be forwarded to another host, and proxy settings from the environment are ignored.
"""

from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from urllib.parse import quote

MAX_STATE_BYTES = 64 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
UNAVAILABLE_STATES = {"unavailable", "unknown", ""}


class FetchError(Exception):
    """Home Assistant could not give us the image. ``reason`` picks the offline text."""

    reason = "unreachable"


class Unreachable(FetchError):
    reason = "unreachable"


class Unauthorized(FetchError):
    reason = "unauthorized"


class Missing(FetchError):
    reason = "missing"


class Unavailable(FetchError):
    reason = "unavailable"


class BadImage(FetchError):
    reason = "bad_image"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Unreachable(f"Home Assistant answered with a redirect ({code}); refused")


def build_opener(ca_file: str = "") -> urllib.request.OpenerDirector:
    context = ssl.create_default_context(cafile=ca_file or None)
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=context),
        _NoRedirect(),
    )


class HomeAssistant:
    def __init__(
        self,
        base_url: str,
        token: str,
        entity_id: str,
        *,
        timeout: float = 10.0,
        opener: urllib.request.OpenerDirector | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._token = token
        self._entity = quote(entity_id, safe="._")
        self._timeout = timeout
        self._opener = opener or build_opener()

    def __repr__(self) -> str:
        return f"HomeAssistant({self._base!r}, entity={self._entity!r})"

    def _get(self, path: str, limit: int) -> tuple[bytes, str]:
        request = urllib.request.Request(
            self._base + path,
            headers={"Authorization": "Bearer " + self._token},
            method="GET",
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                body = response.read(limit + 1)
                content_type = response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as error:
            error.close()
            if error.code in (401, 403):
                raise Unauthorized(
                    f"Home Assistant refused the token ({error.code})"
                ) from None
            if error.code == 404:
                raise Missing(f"Home Assistant does not know {path} (404)") from None
            raise Unreachable(f"Home Assistant answered {error.code}") from None
        except FetchError:
            raise
        except (urllib.error.URLError, OSError, ValueError) as error:
            reason = getattr(error, "reason", error)
            raise Unreachable(f"cannot reach Home Assistant: {reason}") from None
        if len(body) > limit:
            raise BadImage(f"answer from {path} is larger than {limit} bytes")
        return body, content_type

    def state(self) -> str:
        """The entity's state: for an image entity, when the image last changed."""
        body, _ = self._get(f"/api/states/{self._entity}", MAX_STATE_BYTES)
        try:
            data = json.loads(body)
            value = data["state"]
        except (ValueError, KeyError, TypeError):
            raise Unreachable("unexpected state answer from Home Assistant") from None
        if not isinstance(value, str) or value in UNAVAILABLE_STATES:
            raise Unavailable("the screen image is not available in Home Assistant")
        return value

    def image(self) -> bytes:
        body, content_type = self._get(
            f"/api/image_proxy/{self._entity}", MAX_IMAGE_BYTES
        )
        if not content_type.startswith("image/"):
            raise BadImage("Home Assistant did not send an image")
        return body

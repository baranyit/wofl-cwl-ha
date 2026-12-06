"""ebusd's HTTP JSON API: the READ transport. GET only, no query parameters.

ebusd (``--httpport``) serves its cache of decoded messages as JSON:

``GET /data``            ``{"global": {"version": "26.1", "signal": true, ...}, ...}``
``GET /data/<circuit>``  ``{"global": {...}, "<circuit>": {"messages": {"<name>": {...}}}}``

with each message ``{"name", "passive", "lastup": <unix s>, "fields": {"<field>": {"value": v}}}``
(``lastup`` is 0 until the message is seen). Query parameters such as ``required``, ``poll`` or
``maxage`` make ebusd *query the bus*; this module never sends any (invariant 1 in AGENTS.md).
Source: https://github.com/john30/ebusd/wiki/3.2.-HTTP-client
"""

from __future__ import annotations

from typing import Any, Protocol

import aiohttp

from .errors import ProtocolError, TransportError


class JsonBackend(Protocol):
    async def get_json(self, path: str) -> Any: ...


def data_path(circuit: str | None = None) -> str:
    """``/data`` or ``/data/<circuit>``; never with a query string."""
    if circuit is None:
        return "/data"
    if not circuit.isidentifier():
        raise ValueError(f"invalid circuit name: {circuit!r}")
    return f"/data/{circuit}"


class AiohttpJsonBackend:
    """GET requests against one ebusd, through Home Assistant's shared aiohttp session."""

    def __init__(
        self, session: aiohttp.ClientSession, host: str, port: int, timeout: float
    ) -> None:
        self._session = session
        self._base = f"http://{host}:{port}"
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def get_json(self, path: str) -> Any:
        try:
            async with self._session.get(self._base + path, timeout=self._timeout) as response:
                if response.status != 200:
                    raise TransportError(f"ebusd answered HTTP {response.status}")
                return await response.json(content_type=None)
        except (aiohttp.ClientResponseError, aiohttp.ContentTypeError, ValueError) as err:
            raise ProtocolError(f"ebusd did not answer with JSON ({type(err).__name__})") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            # The exception text carries the address; logs and diagnostics must not.
            raise TransportError(f"cannot reach ebusd ({type(err).__name__})") from err

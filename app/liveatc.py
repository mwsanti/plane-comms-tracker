"""LiveATC.net audio proxy.

LiveATC returns HTTP 403 to cross-origin / missing-User-Agent requests, so the
browser cannot point an <audio> element straight at a feed. This module proxies
each feed through the backend as a same-origin MP3 stream:

  1. resolve(mount): GET https://www.liveatc.net/play/<mount>.pls with a browser
     User-Agent + Referer, parse the `File1=` line to the current stream URL
     (LiveATC rotates which node serves a mount, so resolve every time).
  2. open(mount): connect to that URL and return the streaming response ONLY if
     the node answers 200. A feed whose volunteer receiver is offline answers
     "404 Not Available" — open() raises so the caller can send a clean 502
     instead of starting a 200 response that dies mid-stream.
  3. body(resp): yield raw audio/mpeg chunks, closing the upstream when done.

Only mounts in config.ALLOWED_MOUNTS are honored — the proxy must never fetch an
arbitrary caller-supplied URL.
"""
import asyncio
import time

import httpx

from . import config

# d.liveatc.net round-robins each request to a streaming node, but not every node
# carries every mount — a bad pick answers 404 / resets the connection. Retry the
# whole resolve+connect a few times so we eventually land on a node that has it.
# (A feed whose volunteer source is offline answers 404 from EVERY node — those
# fail all attempts and surface as "offline".)
_OPEN_ATTEMPTS = 5
_RETRY_DELAY = 0.4  # seconds between attempts

# Live up/down status of every feed, cached so the dashboard can poll cheaply.
_STATUS_TTL = 45.0          # seconds
_STATUS_CONCURRENCY = 4     # cap simultaneous probes so we stay polite to LiveATC
_status_cache: dict = {"ts": 0.0, "data": {}}

_client: httpx.AsyncClient | None = None
_HEADERS = {
    "User-Agent": config.LIVEATC_USER_AGENT,
    "Referer": config.LIVEATC_REFERER,
}


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        # follow_redirects: a mount's File1 node often 30x to the serving node.
        # Short connect timeout so a dead node fails fast and we retry the next one
        # (or return 503 quickly) instead of hanging the browser; read stays long
        # because the stream itself is open-ended.
        timeout = httpx.Timeout(connect=5.0, read=30.0, write=5.0, pool=5.0)
        _client = httpx.AsyncClient(timeout=timeout, headers=_HEADERS, follow_redirects=True)
    return _client


async def resolve(mount: str) -> str:
    """Return the current MP3 stream URL for a mount via its .pls playlist."""
    r = await _get_client().get(config.LIVEATC_PLS.format(mount=mount))
    r.raise_for_status()
    for line in r.text.splitlines():
        if line.strip().lower().startswith("file1="):
            url = line.split("=", 1)[1].strip()
            if url:
                return url
    raise ValueError(f"no File1 in playlist for mount '{mount}'")


async def open(mount: str) -> httpx.Response:
    """Connect to the live stream and return the response once a node answers 200.

    Retries across d.liveatc.net's round-robin nodes (a wrong node 404s or resets).
    Raises the last error if every attempt fails — a genuinely offline feed fails
    all attempts — so the caller can reject cleanly *before* committing to a 200
    StreamingResponse.
    """
    last_err: Exception | None = None
    for attempt in range(_OPEN_ATTEMPTS):
        try:
            url = await resolve(mount)
            req = _get_client().build_request("GET", url)
            resp = await _get_client().send(req, stream=True)
            try:
                resp.raise_for_status()
            except Exception:
                await resp.aclose()
                raise
            return resp
        except Exception as e:  # noqa: BLE001 - 404 / reset / timeout -> retry next node
            last_err = e
            if attempt < _OPEN_ATTEMPTS - 1:
                await asyncio.sleep(_RETRY_DELAY)
    raise last_err  # type: ignore[misc]  # loop ran at least once


async def _check(mount: str, sem: asyncio.Semaphore) -> bool:
    """True if the feed currently delivers a 200 stream.

    Two probe attempts, not one: d.liveatc.net round-robins nodes and a single
    unlucky pick can reset/404 a mount that is actually live, which would flag a
    healthy feed "down" in the UI.
    """
    async with sem:
        for attempt in range(2):
            try:
                url = await resolve(mount)
                req = _get_client().build_request("GET", url)
                resp = await _get_client().send(req, stream=True)
                ok = resp.status_code == 200
                await resp.aclose()
                if ok:
                    return True
            except Exception:  # noqa: BLE001 - any failure means "not playable now"
                pass
            if attempt == 0:
                await asyncio.sleep(_RETRY_DELAY)
        return False


async def statuses() -> dict:
    """Return {mount: bool} live status for all feeds, cached for _STATUS_TTL."""
    now = time.monotonic()
    if _status_cache["data"] and (now - _status_cache["ts"]) < _STATUS_TTL:
        return _status_cache["data"]
    mounts = sorted(config.ALLOWED_MOUNTS)
    sem = asyncio.Semaphore(_STATUS_CONCURRENCY)
    results = await asyncio.gather(*(_check(m, sem) for m in mounts))
    data = dict(zip(mounts, results))
    _status_cache.update(ts=now, data=data)
    return data


async def body(resp: httpx.Response):
    """Yield audio/mpeg bytes from an already-opened response, then close it."""
    try:
        async for chunk in resp.aiter_bytes(8192):
            yield chunk
    finally:
        await resp.aclose()


async def aclose() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None

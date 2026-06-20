"""Live aircraft feed from the internet (no HackRF, no key).

Primary: airplanes.live  /v2/point/{lat}/{lon}/{radius_nm}   (keyless, ~1 rps)
Fallback: adsb.fi        /v3/lat/{lat}/lon/{lon}/dist/{nm}    (keyless, same schema)

Both return ADSBExchange-v2 JSON: {"ac": [ {hex, flight, lat, lon, alt_baro,
alt_geom, gs, track, baro_rate, geom_rate, squawk, r, t, ...}, ... ], "now": ...}.
alt_baro is an int OR the string "ground". Verified live 2026-06-20.

The backend caches the last upstream response for ADSB_CACHE_TTL seconds so any
number of browser polls stays under the provider's rate limit, and serves the
last good payload if upstream errors (stale-while-error) so the map never blanks.
"""
import time
import httpx

from . import config

_PRIMARY = "https://api.airplanes.live/v2/point/{lat}/{lon}/{nm}"
_FALLBACK = "https://opendata.adsb.fi/api/v3/lat/{lat}/lon/{lon}/dist/{nm}"

_client: httpx.AsyncClient | None = None
_cache = {"ts": 0.0, "data": None, "source": None, "error": None}


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=8.0,
            headers={"User-Agent": config.ADSB_USER_AGENT},
        )
    return _client


async def _fetch(url: str) -> dict:
    r = await _get_client().get(url)
    r.raise_for_status()
    return r.json()


async def get_aircraft() -> dict:
    """Return {ac, now, source, error, total, stale}. Cached + fallback + stale-on-error."""
    now = time.monotonic()
    if _cache["data"] is not None and (now - _cache["ts"]) < config.ADSB_CACHE_TTL:
        return _shape(_cache["data"], _cache["source"], _cache["error"], stale=False)

    lat, lon, nm = config.CENTER_LAT, config.CENTER_LON, config.ADSB_RADIUS_NM
    primary = _PRIMARY.format(lat=lat, lon=lon, nm=nm)
    fallback = _FALLBACK.format(lat=lat, lon=lon, nm=nm)

    for url, source in ((primary, "airplanes.live"), (fallback, "adsb.fi")):
        try:
            data = await _fetch(url)
            _cache.update(ts=now, data=data, source=source, error=None)
            return _shape(data, source, None, stale=False)
        except Exception as e:  # noqa: BLE001 - any network/parse failure -> try next
            last_err = f"{source}: {type(e).__name__}: {e}"

    # both upstreams failed -> serve last good payload if we have one
    if _cache["data"] is not None:
        _cache["error"] = last_err
        return _shape(_cache["data"], _cache["source"], last_err, stale=True)
    return {"ac": [], "now": None, "source": None, "error": last_err, "total": 0, "stale": True}


def _shape(data: dict, source: str | None, error: str | None, stale: bool) -> dict:
    ac = data.get("ac") or []
    return {
        "ac": ac,
        "now": data.get("now"),
        "source": source,
        "error": error,
        "total": len(ac),
        "stale": stale,
    }


async def aclose() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None

"""Plane Comms Tracker — FastAPI backend.

Serves the single-page GUI and two groups of endpoints:
  GET  /api/config              -> map center, radius, airport markers, feeds
  GET  /api/aircraft            -> cached live ADS-B feed (internet, no HackRF)
  GET  /api/comms/feeds         -> LiveATC feed list, grouped by airport
  GET  /api/comms/stream/{mount}-> proxied same-origin MP3 of one LiveATC feed

ATC voice is pulled from LiveATC.net (the local HackRF can't hear airband here),
proxied through the backend because LiveATC 403s cross-origin browser requests.

Run:  uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import adsb, config, liveatc

_STATIC = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await adsb.aclose()
    await liveatc.aclose()


app = FastAPI(title="Plane Comms Tracker", lifespan=lifespan)


@app.get("/")
async def index():
    return FileResponse(_STATIC / "index.html")


@app.get("/api/config")
async def get_config():
    return {
        "center": {"lat": config.CENTER_LAT, "lon": config.CENTER_LON},
        "zoom": config.MAP_ZOOM,
        "radius_nm": config.ADSB_RADIUS_NM,
        "airports": [
            {"icao": i, "name": n, "lat": la, "lon": lo}
            for (i, n, la, lo) in config.AIRPORTS
        ],
        "feeds": config.LIVEATC_FEEDS,
    }


@app.get("/api/aircraft")
async def get_aircraft():
    return await adsb.get_aircraft()


@app.get("/api/comms/feeds")
async def get_feeds():
    return {"feeds": config.LIVEATC_FEEDS}


@app.get("/api/comms/status")
async def get_status():
    """Live up/down status per feed mount (cached) so the UI can flag dead feeds."""
    return {"status": await liveatc.statuses()}


@app.get("/api/comms/stream/{mount}")
async def comms_stream(mount: str):
    if mount not in config.ALLOWED_MOUNTS:
        raise HTTPException(status_code=404, detail="unknown feed")
    # Connect + check status BEFORE returning a 200 body. A feed whose volunteer
    # receiver is offline answers 404 Not Available; surface that as a clean 503
    # so the browser shows "feed offline" instead of a broken stream.
    try:
        resp = await liveatc.open(mount)
    except Exception as e:  # noqa: BLE001 - offline feed / network error -> 503
        raise HTTPException(status_code=503, detail="feed offline or unavailable") from e
    # no-store: it's a live stream, never cache; body() owns the upstream conn.
    return StreamingResponse(
        liveatc.body(resp),
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )


# static assets (app.js, styles.css) at /static/*
app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")

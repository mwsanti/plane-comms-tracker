"""Plane Comms Tracker — FastAPI backend.

Serves the single-page GUI and three groups of endpoints:
  GET  /api/config            -> map center, radius, airport markers, presets
  GET  /api/aircraft          -> cached live ADS-B feed (internet, no HackRF)
  POST /api/comms/listen      -> tune HackRF to an airband AM channel
  POST /api/comms/stop        -> stop the radio
  GET  /api/comms/status      -> now-playing / volume / squelch / error
  POST /api/comms/set         -> live volume + squelch

Run:  uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import adsb, config
from .radio import radio

_STATIC = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    radio.stop()
    await adsb.aclose()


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
        "presets": config.PRESETS,
        "airband": {"min": config.AIRBAND_MIN_MHZ, "max": config.AIRBAND_MAX_MHZ},
    }


@app.get("/api/aircraft")
async def get_aircraft():
    return await adsb.get_aircraft()


class ListenReq(BaseModel):
    freq: float           # MHz
    label: str = ""


class AudioReq(BaseModel):
    volume: int | None = None
    squelch: int | None = None


@app.post("/api/comms/listen")
async def comms_listen(req: ListenReq):
    return radio.listen(req.freq, req.label)


@app.post("/api/comms/stop")
async def comms_stop():
    return radio.stop()


@app.get("/api/comms/status")
async def comms_status():
    return radio.status()


@app.post("/api/comms/set")
async def comms_set(req: AudioReq):
    return radio.set_audio(volume=req.volume, squelch=req.squelch)


# static assets (app.js, styles.css) at /static/*
app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")

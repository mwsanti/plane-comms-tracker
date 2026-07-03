# Plane Comms Tracker

A local web app that **tracks aircraft** on a live map *and* lets you **listen to
ATC voice** — in one screen. Everything comes from the internet; no SDR required.

- **Planes** come from free, keyless ADS-B (airplanes.live, with adsb.fi fallback).
- **Comms** stream from **LiveATC.net** volunteer receivers, proxied through the
  backend so the browser can play them. (The local HackRF can't hear airband at
  this location — see *Why LiveATC* below.)

Centered on **Frederick, MD (KFDK)** with feeds for Frederick, Hagerstown,
Dulles, Reagan, and BWI. Edit `app/config.py` to change location/radius and the
LiveATC feed list.

## Run

```
run.bat
```

or manually:

```
C:\Users\mwsan\HackRF\aetherlink-venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

then open <http://127.0.0.1:8000>.

## Using it

- **Map / table** update every 5 s. Click a plane or a table row to locate it;
  rows are sorted by distance from KFDK. Marker color = altitude band
  (red < 5k ft, orange < 18k, yellow < 30k, green ≥ 30k, grey = on ground).
- **Comms panel:** click a LiveATC feed to start listening. The browser plays the
  stream; adjust **Volume**, hit **Stop** to end. Feeds are *named receiver
  bundles* (a feed may carry several frequencies), not per-MHz tuning.

## Why LiveATC instead of the HackRF

Tested 2026-06-20 at Frederick MD: this HackRF + antenna is **too weak across VHF**
to hear airband — NOAA Weather Radio (162.55, a strong continuous signal) measured
only ~14 dB SNR (a healthy antenna gives 30–50); continuous airband (AWOS/ATIS) was
~0 dB, buried in noise. The demod chain was correct — the bottleneck was antenna +
placement. Rather than wait on a hardware upgrade (better whip + FM band-stop
filter), ATC voice now streams from LiveATC.net, which sidesteps reception entirely.

The HackRF demod engine was removed (`app/radio.py`, sounddevice/numpy/scipy). The
old reception-analysis scripts in `diagnostics/` remain for reference if you ever
revive a local-RX path; they need numpy/scipy installed separately.

## How the LiveATC proxy works

LiveATC returns **HTTP 403** to cross-origin / no-User-Agent requests, so a browser
can't point `<audio>` straight at a feed. The backend proxies it:

1. `app/liveatc.py` `resolve(mount)` fetches `https://www.liveatc.net/play/<mount>.pls`
   with a browser User-Agent + Referer and parses the `File1=` stream URL (LiveATC
   rotates which node serves a mount, so it resolves on every listen).
2. `stream(mount)` opens that URL and yields `audio/mpeg` chunks.
3. `/api/comms/stream/{mount}` serves it same-origin. Only mounts in
   `config.ALLOWED_MOUNTS` are honored, so the proxy can't fetch arbitrary URLs.

Feed mounts were verified live on 2026-07-03. LiveATC **renames mounts** when
feeders are rebuilt (2026-07: KIAD went from `kiad`/`kiad3`/… to granular
`kiad1_*`, KBWI to `kbwi_es_*`), so if a feed goes permanently dark, check
`https://www.liveatc.net/search/?icao=<icao>` in a browser (it 403s scripted
fetches) for the current mount names and update `LIVEATC_FEEDS` in
`app/config.py`. The GUI also polls `/api/comms/status` and grays out feeds
whose volunteer receiver is offline right now.

## Files

```
app/config.py    location, ADS-B radius, LiveATC feed list   <- edit this
app/adsb.py      cached, keyless internet aircraft feed (+ fallback)
app/liveatc.py   LiveATC .pls resolver + MP3 stream proxy
app/main.py      FastAPI: serves the page + /api/* endpoints
static/          single-page GUI (Leaflet map, table, comms panel)
diagnostics/     legacy HackRF reception test scripts (need numpy/scipy)
```

## Legal / etiquette

Receive-only. Listening to airband/ATC is legal in the US. ADS-B feeds are free for
personal, non-commercial use at ~1 request/second (the backend caches to stay under
that). LiveATC audio is for personal use — don't redistribute it. Don't use any of
this data commercially.

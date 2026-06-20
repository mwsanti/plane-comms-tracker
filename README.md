# Plane Comms Tracker

A local web app that **tracks aircraft** on a live map *and* lets you **listen to
airband ATC voice** through the HackRF — in one screen.

- **Planes** come from the internet (free, keyless ADS-B: airplanes.live, with
  adsb.fi fallback). No HackRF needed for plane positions.
- **Comms** come from the **HackRF One** tuned to airband AM (108–137 MHz),
  demodulated in Python and played on your PC speakers.

This split is deliberate: one HackRF has one tuner and can't sit on 1090 MHz
(ADS-B) and a VHF voice channel at the same time — so the internet feeds the
planes and the radio is dedicated to the audio.

Centered on **Frederick, MD (KFDK)** with presets for KFDK, Dulles, BWI, and
Reagan. Edit `app/config.py` to change location, radius, and frequency presets.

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
  rows are sorted by distance from KFDK. Marker color = altitude band.
- **Comms panel:** click a frequency preset (or type a manual MHz) and hit
  **Listen**. Adjust **Volume** and **Squelch** live. **Stop** releases the radio.
- Marker/row colors: red < 5k ft, orange < 18k, yellow < 30k, green ≥ 30k, grey = on ground.

## HackRF notes

- **Only one program can own the HackRF.** Close **SDR++** and **SDRTrunk**
  before clicking Listen, or you'll get an open/stream error in the comms panel.
- Sample rate is locked at the HackRF minimum **2 Msps** because `hackrf_info`
  warned of multiple devices on the USB bus. If you hear periodic clicks/dropouts,
  move the HackRF to its own USB port/hub and use a good cable.
- Tuning uses a **250 kHz LO offset** to keep the HackRF DC spike out of the audio.
- **Keep the RF amp OFF** (`RF_AMP = 0`). The HackRF has no preselector; the strong
  FM-broadcast band overloads the front end and clips the 8-bit ADC if the amp is on.

## Reception reality (read if you get only static)

Tested 2026-06-20 at Frederick MD: this HackRF + antenna is **weak across VHF** —
NOAA Weather Radio (162.55, a very strong continuous signal) measured only ~14 dB
SNR (a healthy antenna gives 30–50). Continuous airband (AWOS/ATIS) was ~0 dB =
buried in noise. The demod chain is correct (it locks carriers exactly where
expected); the bottleneck is **antenna + placement**. To actually hear airband:

1. **Better antenna** — a ~58 cm telescopic whip (¼-wave for ~125 MHz) or a
   dedicated airband antenna. The stock stub is too small.
2. **Placement** — VHF airband is line-of-sight; near a window or outdoors helps a lot.
3. **FM band-stop filter** (~$10–30) — biggest single upgrade; stops the overload so
   you can run more gain.
4. Default **Squelch is 0** (monitor mode) since reception is marginal — you hear
   hiss, then voice when a strong transmission comes through.

Re-check reception after any antenna change with the scripts in `diagnostics/`:
`carrier_check.py` (channel SNR), `sweep_top.py` (strongest channels),
`analyze2.py` (is a capture real voice or static), `demod_wav.py` (capture → WAV).

## Files

```
app/config.py   location, ADS-B radius, airband frequency presets   <- edit this
app/adsb.py     cached, keyless internet aircraft feed (+ fallback)
app/radio.py    HackRF airband AM demod engine (DSP + sounddevice)
app/main.py     FastAPI: serves the page + /api/* endpoints
static/         single-page GUI (Leaflet map, table, comms panel)
diagnostics/    SDR reception test scripts (capture/analyze IQ)
```

## Legal / etiquette

Receive-only. Listening to airband/ATC is legal in the US. The ADS-B feeds are
free for personal, non-commercial use at ~1 request/second (the backend caches to
stay under that). Don't redistribute the data commercially.

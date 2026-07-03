"""Static config: receiver location, ADS-B query, airband frequency presets.

All user-tunable knobs live here so the rest of the app reads one source of truth.
Frequencies verified 2026-06-20 for the Frederick MD area (KFDK + nearby
KIAD/KBWI/KDCA). Edit PRESETS to add your own channels.
"""

# --- Receiver / map center: Frederick Municipal Airport (KFDK) ---
CENTER_LAT = 39.4175
CENTER_LON = -77.3744
MAP_ZOOM = 9                 # ~60 nm view; covers KFDK + Dulles/BWI/Reagan traffic

# --- ADS-B internet feed ---
ADSB_RADIUS_NM = 75          # airplanes.live cap is 250 nm; 75 covers all 4 airports
ADSB_CACHE_TTL = 4.0         # seconds; backend caches upstream to respect ~1 rps limit
ADSB_USER_AGENT = "plane-comms-tracker/1.0 (personal, non-commercial)"

# Reference airport markers drawn on the map: (icao, name, lat, lon)
AIRPORTS = [
    ("KFDK", "Frederick Muni", 39.4175, -77.3744),
    ("KHGR", "Hagerstown Rgnl", 39.7079, -77.7295),
    ("KIAD", "Dulles Intl", 38.9531, -77.4565),
    ("KBWI", "Baltimore/Washington", 39.1754, -76.6683),
    ("KDCA", "Reagan National", 38.8512, -77.0402),
]

# --- LiveATC.net online audio feeds ---
# Reception at this location is too marginal for the HackRF to hear airband, so
# ATC voice comes from LiveATC.net's volunteer receivers instead. Feeds are NAMED
# RECEIVER BUNDLES (one feed may carry several frequencies), keyed by mount point,
# NOT per-MHz channels. The backend proxies each mount's MP3 so the browser plays
# it same-origin (LiveATC blocks cross-origin / no-UA hotlinking with HTTP 403).
#
# Every mount below was verified live on the LiveATC airport pages on 2026-07-03.
# LiveATC RENAMES mounts when feeders are rebuilt (2026-07: KIAD went from
# kiad/kiad3/... to granular kiad1_*/kiad2_*, KBWI to kbwi_es_*), so when a feed
# goes permanently dark, re-scrape https://www.liveatc.net/search/?icao=<icao>
# for the current mount names. KFDK gained a volunteer feed in 2026-07 (it had
# none in June); kfdk2 bundles Del/Gnd/Twr/CTAF on one stream.
LIVEATC_PLS = "https://www.liveatc.net/play/{mount}.pls"
LIVEATC_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120 Safari/537.36"
)
LIVEATC_REFERER = "https://www.liveatc.net/"

LIVEATC_FEEDS = [
    {
        "airport": "KFDK Frederick",
        "feeds": [
            {"mount": "kfdk2", "label": "Del / Gnd / Twr / CTAF"},
            {"mount": "kfdk2_atis", "label": "ATIS"},
        ],
    },
    {
        "airport": "KHGR Hagerstown",
        "feeds": [
            {"mount": "kmrb1_khgr_twr", "label": "Tower"},
            {"mount": "kmrb1_zdc_hgr", "label": "Washington Center (Sector 06)"},
        ],
    },
    {
        "airport": "KIAD Dulles",
        "feeds": [
            {"mount": "kiad1_twr_1c19c_120250", "label": "Tower (1C/19C)"},
            {"mount": "kiad1_twr_1l19r_134425", "label": "Tower (1L/19R)"},
            {"mount": "kiad1_gnd_east_121900", "label": "Ground (East)"},
            {"mount": "kiad1_atis", "label": "ATIS"},
            {"mount": "kiad1_app_mulrr_126100", "label": "Potomac App/Dep (MULRR)"},
            {"mount": "kiad1_dep_n_asper_125050", "label": "Potomac Departure (North)"},
        ],
    },
    {
        "airport": "KDCA Reagan",
        "feeds": [
            {"mount": "kdca", "label": "Tower / Approach"},
            {"mount": "kdca1_twr", "label": "Tower"},
            {"mount": "kdca1_gnd", "label": "Ground"},
            {"mount": "kdca1_dep", "label": "Potomac Departure"},
            {"mount": "kdca1_app_final", "label": "Potomac Approach (DCA Final)"},
            {"mount": "kdca4_heli", "label": "Tower / Helicopter"},
        ],
    },
    {
        "airport": "KBWI Baltimore",
        "feeds": [
            {"mount": "kbwi_es_twr", "label": "Tower"},
            {"mount": "kbwi_es_gnd", "label": "Ground"},
            {"mount": "kbwi_es_app_124550", "label": "Potomac Approach (GRACO)"},
            {"mount": "kbwi_es_final", "label": "Potomac App (BWI Final)"},
        ],
    },
]

# Flat set of allowed mounts — the stream proxy refuses anything not listed here
# so it can't be turned into an open proxy for arbitrary URLs.
ALLOWED_MOUNTS = frozenset(
    f["mount"] for g in LIVEATC_FEEDS for f in g["feeds"]
)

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

# --- HackRF airband receiver ---
HACKRF_TRANSFER = r"C:\Users\mwsan\HackRF\hackrf-env\Library\bin\hackrf_transfer.exe"
AIRBAND_MIN_MHZ = 108.0
AIRBAND_MAX_MHZ = 137.0

# Reference airport markers drawn on the map: (icao, name, lat, lon)
AIRPORTS = [
    ("KFDK", "Frederick Muni", 39.4175, -77.3744),
    ("KIAD", "Dulles Intl", 38.9531, -77.4565),
    ("KBWI", "Baltimore/Washington", 39.1754, -76.6683),
    ("KDCA", "Reagan National", 38.8512, -77.0402),
]

# Airband AM voice presets, grouped by airport. (label, mhz)
PRESETS = [
    {
        "airport": "KFDK Frederick Muni",
        "channels": [
            {"label": "CTAF / Tower", "mhz": 132.400},
            {"label": "Ground / Clnc", "mhz": 121.975},
            {"label": "ASOS/AWOS", "mhz": 124.875},
            {"label": "Potomac Approach", "mhz": 125.525},
            {"label": "Leesburg RCO", "mhz": 126.900},
        ],
    },
    {
        "airport": "KIAD Dulles",
        "channels": [
            {"label": "ATIS", "mhz": 134.850},
            {"label": "Tower", "mhz": 120.100},
            {"label": "Ground", "mhz": 121.900},
            {"label": "Clnc Delivery", "mhz": 135.700},
        ],
    },
    {
        "airport": "KBWI Baltimore",
        "channels": [
            {"label": "ATIS", "mhz": 127.800},
            {"label": "Tower", "mhz": 119.400},
            {"label": "Ground", "mhz": 121.900},
            {"label": "Clnc Delivery", "mhz": 118.050},
        ],
    },
    {
        "airport": "KDCA Reagan",
        "channels": [
            {"label": "D-ATIS", "mhz": 132.650},
            {"label": "Tower", "mhz": 119.100},
            {"label": "Ground", "mhz": 121.700},
            {"label": "Potomac Approach", "mhz": 119.850},
            {"label": "Potomac Departure", "mhz": 118.950},
        ],
    },
]

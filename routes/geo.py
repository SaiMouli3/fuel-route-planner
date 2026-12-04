import csv
import math
import re
from functools import lru_cache
from pathlib import Path

# US Census 2025 Gazetteer (places + county subdivisions), trimmed to state,key,lat,lon
PLACES_FILE = Path(__file__).parent / "data" / "us_places.csv"
EARTH_RADIUS_MILES = 3958.8


def city_key(name):
    # Normalise "Saint Louis" / "St. Louis" / "ST LOUIS " to the same lookup key
    name = name.strip().lower().replace("saint ", "st ").replace("mount ", "mt ").replace("fort ", "ft ")
    return re.sub(r"[^a-z0-9]", "", name)


@lru_cache(maxsize=1)
def places():
    # Loaded once per process, ~48k rows, used for offline geocoding (no API calls)
    with open(PLACES_FILE, newline="") as f:
        return {(r["state"], r["key"]): (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f)}


def geocode_city(city, state):
    return places().get((state.strip().upper(), city_key(city)))


def parse_location(text):
    """Accept "lat,lon" or "City, ST" and return (lat, lon), or raise ValueError."""
    text = (text or "").strip()
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text)
    if m:
        lat, lon = float(m[1]), float(m[2])
    else:
        m = re.fullmatch(r"(.+?)[,\s]+([A-Za-z]{2})", text)
        point = m and geocode_city(m[1], m[2])
        if not point:
            raise ValueError(f"Unknown location '{text}'. Use 'City, ST' or 'lat,lon'.")
        lat, lon = point
    # ponytail: rough box for the contiguous US, swap for a real boundary if AK/HI matter
    if not (24 <= lat <= 50 and -125 <= lon <= -66):
        raise ValueError(f"Location '{text}' is outside the USA.")
    return lat, lon


def haversine(lat1, lon1, lat2, lon2):
    # Great-circle distance in miles
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))

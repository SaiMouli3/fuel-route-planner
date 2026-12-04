import json
import math
from functools import lru_cache
from urllib.error import URLError
from urllib.request import Request, urlopen

from django.core.cache import cache

from .geo import haversine
from .models import Station

# Free public OSRM server, full geometry as polyline6 (5x smaller than GeoJSON)
OSRM_URL = "https://router.project-osrm.org/route/v1/driving/{},{};{},{}?overview=full&geometries=polyline6"
METERS_PER_MILE = 1609.344
MAX_RANGE_MILES = 500
MPG = 10
MAX_DETOUR_MILES = 10  # Station counts as "on the route" if its city is this close to the road
SAMPLE_MILES = 2  # Spacing of route points used to match stations
GRID_DEG = 0.25  # Spatial grid cell (~17 miles), must stay larger than MAX_DETOUR_MILES
MAX_OUTPUT_POINTS = 2000  # Route points returned to the client, enough for a smooth map line


class RoutingError(Exception):
    pass


def get_route(start, finish):
    """The only external call: exactly one OSRM request per trip."""
    url = OSRM_URL.format(start[1], start[0], finish[1], finish[0])  # OSRM wants lon,lat
    try:
        with urlopen(Request(url, headers={"User-Agent": "fuelroute-django"}), timeout=15) as resp:
            data = json.load(resp)
    except (URLError, TimeoutError, ValueError) as exc:
        raise RoutingError(f"Routing service unavailable: {exc}") from exc
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(f"No route found ({data.get('code')}).")
    return data["routes"][0]


def decode_polyline(encoded, precision=6):
    """Google encoded-polyline decoder, returns [[lon, lat], ...] like GeoJSON."""
    coords, index, lat, lon, factor = [], 0, 0, 0, 10 ** precision
    while index < len(encoded):
        deltas = []
        for _ in range(2):  # Each point is a lat delta then a lon delta
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat, lon = lat + deltas[0], lon + deltas[1]
        coords.append([lon / factor, lat / factor])
    return coords


@lru_cache(maxsize=1)
def all_stations():
    # ponytail: stations cached in memory per process, restart after re-running load_stations
    return list(Station.objects.all())


def sample_route(coords, total_miles):
    """Turn the polyline into (mile, lat, lon) points no more than SAMPLE_MILES apart."""
    legs = [haversine(a[1], a[0], b[1], b[0]) for a, b in zip(coords, coords[1:])]
    scale = total_miles / (sum(legs) or 1)  # Stretch straight-line length to OSRM's real road distance
    points, mile = [(0.0, coords[0][1], coords[0][0])], 0.0
    for (lon1, lat1), (lon2, lat2), leg in zip(coords, coords[1:], legs):
        steps = max(1, math.ceil(leg / SAMPLE_MILES))
        for s in range(1, steps + 1):
            t = s / steps
            points.append((mile + leg * t * scale, lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t))
        mile += leg * scale
    return points


def stations_along_route(points):
    """Return [(route_mile, station)] for stations within MAX_DETOUR_MILES of the route, sorted by mile."""
    cell = lambda lat, lon: (math.floor(lat / GRID_DEG), math.floor(lon / GRID_DEG))
    grid = {}
    for p in points:
        grid.setdefault(cell(p[1], p[2]), []).append(p)

    found = []
    for st in all_stations():
        cx, cy = cell(st.lat, st.lon)
        near = [p for dx in (-1, 0, 1) for dy in (-1, 0, 1) for p in grid.get((cx + dx, cy + dy), ())]
        if not near:
            continue
        dist, mile = min((haversine(st.lat, st.lon, p[1], p[2]), p[0]) for p in near)
        if dist <= MAX_DETOUR_MILES:
            found.append((mile, st))
    return sorted(found, key=lambda x: (x[0], x[1].price))


def plan_fuel_stops(stations, total_miles, max_range=MAX_RANGE_MILES, mpg=MPG):
    """
    Greedy cheapest-fuel plan (classic gas-station problem), tank starts full.
    stations: [(route_mile, price, payload)] sorted by mile.
    At each stop: if cheaper stations are in range, buy just enough to reach the cheapest of them,
    otherwise fill up (or buy just enough to finish) and go to the cheapest one in range.
    """
    pos, fuel, price, i = 0.0, float(max_range), math.inf, -1  # fuel is measured in miles of range
    stops = []
    while total_miles - pos > fuel:
        reachable = [j for j in range(i + 1, len(stations)) if stations[j][0] - pos <= max_range]
        # Cheapest (not nearest) cheaper station: ~40% fewer stops for <0.5% extra cost on real routes
        cheaper = min((j for j in reachable if stations[j][1] < price), key=lambda j: stations[j][1], default=None)
        if cheaper is not None:
            target, need = cheaper, stations[cheaper][0] - pos
        elif total_miles - pos <= max_range:
            target, need = None, total_miles - pos
        elif reachable:
            target, need = min(reachable, key=lambda j: stations[j][1]), max_range
        else:
            raise RoutingError(f"No fuel station within {max_range} miles after mile {pos:.0f}.")

        buy = max(0.0, need - fuel)
        if buy > 0:
            # i is never -1 here: from the start the tank is full, so need <= fuel
            gallons = buy / mpg
            stops.append({"mile": stations[i][0], "price": price, "gallons": gallons,
                          "cost": gallons * price, "station": stations[i][2]})
            fuel += buy
        if target is None:
            break
        fuel -= stations[target][0] - pos
        pos, price, i = stations[target][0], stations[target][1], target
    return stops


def plan_trip(start, finish):
    # Whole result cached for a day, repeat trips skip both the OSRM call and the math
    key = "trip:{:.4f},{:.4f}:{:.4f},{:.4f}".format(*start, *finish)
    result = cache.get(key)
    if result is None:
        result = build_plan(start, finish)
        cache.set(key, result, 60 * 60 * 24)
    return result


def build_plan(start, finish):
    route = get_route(start, finish)
    total_miles = route["distance"] / METERS_PER_MILE
    coords = decode_polyline(route["geometry"])
    on_route = stations_along_route(sample_route(coords, total_miles))
    stops = plan_fuel_stops([(m, float(st.price), st) for m, st in on_route], total_miles)

    fuel_stops = [{
        "name": s["station"].name,
        "address": s["station"].address,
        "city": s["station"].city,
        "state": s["station"].state,
        "lat": s["station"].lat,
        "lon": s["station"].lon,
        "route_mile": round(s["mile"], 1),
        "price_per_gallon": round(s["price"], 3),
        "gallons": round(s["gallons"], 2),
        "cost": round(s["cost"], 2),
    } for s in stops]
    return {
        "start": {"lat": start[0], "lon": start[1]},
        "finish": {"lat": finish[0], "lon": finish[1]},
        "distance_miles": round(total_miles, 1),
        "duration_hours": round(route["duration"] / 3600, 1),
        "assumptions": {"max_range_miles": MAX_RANGE_MILES, "mpg": MPG, "starting_tank": "full"},
        "fuel_stops": fuel_stops,
        "total_gallons": round(sum(s["gallons"] for s in stops), 2),
        "total_fuel_cost": round(sum(s["cost"] for s in stops), 2),
        "stations_considered": len(on_route),
        "route": {"type": "LineString", "coordinates": thin(coords)},  # GeoJSON, [lon, lat]
    }


def thin(coords, limit=MAX_OUTPUT_POINTS):
    # Keep every n-th point (plus the last) so the JSON stays small
    step = math.ceil(len(coords) / limit)
    return coords[::step] + ([coords[-1]] if (len(coords) - 1) % step else [])

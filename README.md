# Fuel Route API (Django 6.1)

Give it a start and finish in the USA. It returns the driving route, the cheapest places to fuel up (500-mile range, 10 MPG), and the total fuel cost.

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_stations          # loads fuel-prices-for-be-assessment.csv (~0.3s)
python manage.py runserver
```

## Use

```
GET /api/route/?start=New York, NY&finish=Los Angeles, CA
GET /api/route/?start=40.71,-74.00&finish=34.05,-118.24
GET /map/?start=Dallas, TX&finish=Chicago, IL      # same trip on a Leaflet map
```

The JSON response contains `distance_miles`, `fuel_stops` (station, price, gallons, cost, route mile), `total_gallons`, `total_fuel_cost`, `route` (a GeoJSON LineString) and `map_url`.

## How it works

- **Routing:** one call to the free public [OSRM](https://project-osrm.org/) API per trip. The full result is cached for a day, so a repeat trip makes no call at all.
- **Geocoding:** offline, with no API calls. The CSV has no coordinates, so each station gets its city's centroid from the US Census 2025 Gazetteer (`routes/data/us_places.csv`). About 97% of US rows match. Canadian rows are skipped. Start and finish city names use the same lookup.
- **Stations on route:** stations within 10 miles of the road, found with a spatial grid.
- **Fuel plan:** a greedy cheapest-fuel algorithm. If a cheaper station is in range, buy just enough to reach it. Otherwise fill up and head for the cheapest station in range.
- **Speed:** about 1.3s for a new trip (mostly the OSRM call) and about 2ms when cached.

**Assumptions:** the trip starts with a full tank, so `total_fuel_cost` is what you pay at the stops along the way. Station locations are city centroids, not exact exits.

## Test

```bash
python manage.py test routes
```

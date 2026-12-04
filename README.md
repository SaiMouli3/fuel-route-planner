# Fuel Route API (Django 6.1)

Give it a start and finish in the USA. It returns the driving route, the cheapest places to fuel up (500-mile range, 10 MPG), and the total fuel cost.

![Fuel route demo: the question and the answer on a paper road map](docs/fuel-route-demo.gif)

*30-second explainer. [Watch the full-quality video with music (MP4)](docs/fuel-route-demo.mp4).*

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_stations          # loads fuel-prices-for-be-assessment.csv (~0.3s)
python manage.py runserver
```

## Use

```bash
curl -X POST http://127.0.0.1:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start": "New York, NY", "finish": "Los Angeles, CA"}'

# coordinates work too: {"start": "40.71,-74.00", "finish": "34.05,-118.24"}
```

The same trip on a Leaflet map: `GET /map/?start=Dallas, TX&finish=Chicago, IL`

**Frontend:** open http://127.0.0.1:8000/ for a small planner page. Enter a start and finish to see the route on a map, the total cost and a clickable list of fuel stops.

The JSON response contains `distance_miles`, `fuel_stops` (station, price, gallons, cost, route mile), `total_gallons`, `total_fuel_cost`, `route` (a GeoJSON LineString) and `map_url`.

## How it works

- **Routing:** one call to the free public [OSRM](https://project-osrm.org/) API per trip. The full result is cached for a day, so a repeat trip makes no call at all.
- **Geocoding:** offline, with no API calls. The CSV has no coordinates, so each station gets its city's centroid from the US Census 2025 Gazetteer (`routes/data/us_places.csv`). About 97% of US rows match. Canadian rows are skipped. Start and finish city names use the same lookup.
- **Stations on route:** stations within 10 miles of the road, found with a spatial grid.
- **Fuel plan:** a greedy cheapest-fuel algorithm. If a cheaper station is in range, buy just enough to reach it. Otherwise fill up and head for the cheapest station in range.
- **Speed:** about 1.3s for a new trip (mostly the OSRM call) and about 2ms when cached.

## Assumptions

The assignment leaves some points open. These are the choices we made:

| Topic | Assumption | Why |
|---|---|---|
| Starting fuel | The tank starts **full** (500 miles). | A truck leaves fueled. With an empty tank it could not reach the first station. |
| Total cost | `total_fuel_cost` is only the fuel **bought along the way**. A trip under 500 miles costs $0. | The fuel already in the tank was paid for before the trip. |
| Range and mileage | 500 miles per full tank, 10 MPG, so a full tank holds 50 gallons. | Given in the assignment. |
| How much to buy | Buy only what's needed: enough to reach a cheaper station, or to finish the trip. Fill up only when nothing cheaper is in range. | Cheapest total cost. |
| Which station | When several cheaper stations are in range, head for the **cheapest** one, not the nearest. | Up to 40% fewer stops for under 0.5% extra cost on real routes. |
| Station location | Each station sits at its **city's centre** (US Census data). | The CSV has addresses like "I-44, Exit 283" but no coordinates. |
| On the route | A station counts if it is within **10 miles** of the road. The detour is not added to the distance. | Most truck stops are right at highway exits. |
| Duplicate stations | The CSV repeats some station IDs. We keep each ID's **cheapest** price. | Same place, so the best price is the one you'd pay. |
| Unmatched rows | Canadian rows, and the ~3% of US rows whose town isn't in the Census list, are skipped. | USA-only trips, and no paid geocoding service. |
| Area | Start and finish must be in the **lower 48 states**. | Trucking routes, and OSRM's road data. |
| Prices | Prices are whatever is in the CSV. Reload with `python manage.py load_stations` and restart the server. | Prices come from the given file. |
| Caching | A trip's result is cached for 24 hours. | Repeat requests are instant and make no outside calls. |

## Test

```bash
python manage.py test routes
```

import json
from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .geo import parse_location
from .services import RoutingError, plan_trip


def _plan(data):
    # Shared by the JSON and map views, returns (result, error, status)
    try:
        start = parse_location(data.get("start"))
        finish = parse_location(data.get("finish"))
    except ValueError as exc:
        return None, str(exc), 400
    try:
        return plan_trip(start, finish), None, 200
    except RoutingError as exc:
        return None, str(exc), 502


@csrf_exempt  # JSON API for non-browser clients, no session cookies involved
@require_POST
def route_api(request):
    """POST /api/route/ {"start": "Dallas, TX", "finish": "Chicago, IL"} -> route, fuel stops and total cost."""
    try:
        data = json.loads(request.body)
        assert isinstance(data, dict)
    except (ValueError, AssertionError):
        return JsonResponse({"error": 'Send a JSON body like {"start": "Dallas, TX", "finish": "Chicago, IL"}.'}, status=400)
    result, error, status = _plan(data)
    if error:
        return JsonResponse({"error": error}, status=status)
    params = urlencode({"start": data["start"], "finish": data["finish"]})
    result["map_url"] = request.build_absolute_uri(f"{reverse('route-map')}?{params}")
    return JsonResponse(result)


@require_GET
def route_map(request):
    """Same trip rendered on a Leaflet map (route is cached, so no extra routing call)."""
    if not (request.GET.get("start") or request.GET.get("finish")):
        # Fresh visit: show the empty form instead of an error
        return render(request, "routes/map.html", {"result": None, "error": None, "query": request.GET})
    result, error, status = _plan(request.GET)
    return render(request, "routes/map.html", {"result": result, "error": error, "query": request.GET}, status=status)

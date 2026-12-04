from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from .geo import parse_location
from .services import RoutingError, plan_trip


def _plan(request):
    # Shared by the JSON and map views, returns (result, error, status)
    try:
        start = parse_location(request.GET.get("start"))
        finish = parse_location(request.GET.get("finish"))
    except ValueError as exc:
        return None, str(exc), 400
    try:
        return plan_trip(start, finish), None, 200
    except RoutingError as exc:
        return None, str(exc), 502


@require_GET
def route_api(request):
    """GET /api/route/?start=Dallas, TX&finish=Chicago, IL -> route, fuel stops and total cost."""
    result, error, status = _plan(request)
    if error:
        return JsonResponse({"error": error}, status=status)
    params = urlencode({"start": request.GET["start"], "finish": request.GET["finish"]})
    result["map_url"] = request.build_absolute_uri(f"{reverse('route-map')}?{params}")
    return JsonResponse(result)


@require_GET
def route_map(request):
    """Same trip rendered on a Leaflet map (route is cached, so no extra routing call)."""
    if not (request.GET.get("start") or request.GET.get("finish")):
        # Fresh visit: show the empty form instead of an error
        return render(request, "routes/map.html", {"result": None, "error": None, "query": request.GET})
    result, error, status = _plan(request)
    return render(request, "routes/map.html", {"result": result, "error": error, "query": request.GET}, status=status)

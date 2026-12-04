from django.contrib import admin
from django.urls import path

from routes import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/route/", views.route_api, name="route-api"),  # JSON: route + fuel stops + cost
    path("map/", views.route_map, name="route-map"),  # HTML: same trip on a Leaflet map
    path("", views.route_map, name="home"),  # Frontend page at the site root
]

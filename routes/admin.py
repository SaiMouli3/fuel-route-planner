from django.contrib import admin

from .models import Station

# Browse/search loaded stations at /admin/
admin.site.register(Station, search_fields=["name", "city", "state"], list_display=["name", "city", "state", "price"])

import csv
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from routes.geo import geocode_city
from routes.models import Station


class Command(BaseCommand):
    help = "Load fuel prices CSV into the Station table, geocoding each city offline."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", nargs="?", default="fuel-prices-for-be-assessment.csv")

    def handle(self, csv_path, **opts):
        stations, skipped = {}, 0
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                point = geocode_city(row["City"], row["State"])
                if not point:
                    skipped += 1  # Canadian rows and tiny unincorporated spots
                    continue
                opis_id, price = int(row["OPIS Truckstop ID"]), Decimal(row["Retail Price"])
                # Same ID appears several times, keep its cheapest price
                if opis_id in stations and stations[opis_id].price <= price:
                    continue
                stations[opis_id] = Station(
                    opis_id=opis_id,
                    name=row["Truckstop Name"].strip(),
                    address=row["Address"].strip(),
                    city=row["City"].strip(),
                    state=row["State"].strip(),
                    price=price,
                    lat=point[0],
                    lon=point[1],
                )

        with transaction.atomic():
            Station.objects.all().delete()
            Station.objects.bulk_create(stations.values(), batch_size=1000)
        self.stdout.write(self.style.SUCCESS(f"Loaded {len(stations)} stations, skipped {skipped} rows (no US match)."))

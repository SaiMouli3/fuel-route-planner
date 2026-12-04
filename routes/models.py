from django.db import models


class Station(models.Model):
    # One row per truckstop, cheapest price kept when the CSV repeats an ID
    opis_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    price = models.DecimalField(max_digits=6, decimal_places=3)
    # Coordinates are the city centroid (the CSV only gives highway exits, not lat/lon)
    lat = models.FloatField()
    lon = models.FloatField()

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state}) ${self.price}"

from django.urls import path
from planner.views import cities, home, plan, route_map

base = "private/fuel-planner"
urlpatterns = [
    path(base, home, name="home"),
    path(base + "/api/cities", cities, name="cities"),
    path(base + "/api/route", plan, name="plan"),
    path(base + "/map/<str:token>", route_map, name="map"),
]

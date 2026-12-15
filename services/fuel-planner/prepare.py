"""Run once after changing prices or station coordinates."""
import csv
import json
from pathlib import Path

import geonamescache

ROOT = Path(__file__).resolve().parent


def prepare():
    geo = geonamescache.GeonamesCache(min_city_population=500)
    states = set(geo.get_us_states()) | {"DC"}
    places = {}
    for city in geo.get_cities().values():
        state = city["admin1code"]
        if city["countrycode"] != "US" or state not in states:
            continue
        key = f"{city['name']}, {state}".upper()
        if key not in places or city["population"] > places[key][0]:
            places[key] = (city["population"], [city["longitude"], city["latitude"]])
    cities = {k: v[1] for k, v in places.items()}
    overrides = {}
    path = ROOT / "coordinates.csv"
    if path.exists():
        with path.open(encoding="utf-8-sig") as source:
            for row in csv.DictReader(source):
                overrides[row["id"]] = [float(row["longitude"]), float(row["latitude"])]

    stations = {}
    with (ROOT / "fuel-prices-for-be-assessment.csv").open(encoding="utf-8-sig") as source:
        rows = csv.reader(source)
        next(rows)
        for sid, name, address, city, state, _, retail in rows:
            key = f"{city.strip()}, {state.strip()}".upper()
            point = overrides.get(sid, cities.get(key))
            price = float(retail)
            if state not in states or not point or price <= 0:
                continue
            if sid in stations and stations[sid]["price"] <= price:
                continue
            stations[sid] = dict(id=sid, name=name, address=address, city=key,
                                 price=price, point=point, approximate=sid not in overrides)
    data = dict(cities=cities, stations=list(stations.values()))
    (ROOT / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
    print(f"Loaded {len(cities)} US places and {len(stations)} distinct stations")


if __name__ == "__main__":
    prepare()

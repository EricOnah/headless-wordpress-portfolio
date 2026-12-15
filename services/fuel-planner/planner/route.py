import json
from functools import lru_cache

import numpy as np
import polyline
import requests
import shapely
from django.conf import settings
from django.core.cache import cache
from pyproj import Geod

METER_PER_MILE = 1609.344
CORRIDOR = 5
GEOD = Geod(ellps="WGS84")


@lru_cache(maxsize=1)
def catalog():
    return json.loads((settings.BASE_DIR / "catalog.json").read_text(encoding="utf-8"))


def location(value):
    parts = [p.strip().upper() for p in value.split(",")]
    key = ", ".join(parts)
    if key == "NEW YORK, NY":
        key = "NEW YORK CITY, NY"
    if key not in catalog()["cities"]:
        raise ValueError("Use a known US city and state code, e.g. Chicago, IL.")
    return key


def road(start, finish):
    cities = catalog()["cities"]
    locations = [{"lon": cities[k][0], "lat": cities[k][1]} for k in (start, finish)]
    query = json.dumps({"locations": locations, "costing": "auto"}, separators=(",", ":"))
    key = "road:" + query
    saved = cache.get(key)
    if saved is not None:
        return saved
    response = requests.get(settings.ROUTER, params={"json": query},
                            headers={"User-Agent": "USFuelPlannerAssessment/1.0"},
                            timeout=(4, 15))
    if response.status_code == 400:
        raise ValueError("The routing service could not plan this drive.")
    response.raise_for_status()
    trip = response.json()["trip"]
    coords = polyline.decode(trip["legs"][0]["shape"], precision=6, geojson=True)
    miles = trip["summary"]["length"] / 1.609344
    if len(coords) < 2 or miles <= 0:
        raise ValueError("No driving distance between these locations.")
    cache.set(key, (coords, miles), 3600)
    return coords, miles


def candidates(coords, miles, stations):
    # Spatial index over road segments. Use geodesic lengths for mile markers.
    xy = np.asarray(coords)
    lengths = GEOD.line_lengths(xy[:, 0], xy[:, 1])
    cumulative = np.r_[0, np.cumsum(lengths)]
    segments = shapely.linestrings(np.stack([xy[:-1], xy[1:]], axis=1))
    tree = shapely.STRtree(segments)
    points = shapely.points([s["point"] for s in stations])
    # Broad search in degrees followed by distance checks in meters.
    pi, si = tree.query(points, predicate="dwithin", distance=0.35)
    if not len(pi):
        return []
    fractions = shapely.line_locate_point(segments[si], points[pi], normalized=True)
    nearest = xy[si] + fractions[:, None] * (xy[si + 1] - xy[si])
    _, _, meters = GEOD.inv(shapely.get_x(points[pi]), shapely.get_y(points[pi]),
                            nearest[:, 0], nearest[:, 1])
    best = {}
    seen = set()
    for i in np.argsort(meters):
        if meters[i] > CORRIDOR * METER_PER_MILE:
            break
        if pi[i] in seen:
            continue
        seen.add(pi[i])
        s = stations[pi[i]]
        j = si[i]
        mile = (cumulative[j] + lengths[j] * fractions[i]) * miles / cumulative[-1]
        if 0 < mile < miles and (mile not in best or s["price"] < best[mile]["price"]):
            best[mile] = dict(s, mile=float(mile), offset_miles=round(float(meters[i])/METER_PER_MILE, 2))
    return [best[m] for m in sorted(best)]


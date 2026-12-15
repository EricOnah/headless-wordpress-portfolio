import hashlib
import logging
from functools import wraps
from itertools import islice
from decimal import Decimal, InvalidOperation

import requests
from redis.exceptions import RedisError
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from .fuel import Gap, MPG, RANGE, money, optimize
from .route import candidates, catalog, location, road

logger = logging.getLogger(__name__)


def cache_errors(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except (RedisError, OSError):
            # Do not log connection URLs or exception messages containing credentials.
            logger.error("Planner storage operation failed")
            return JsonResponse({"error": "Route storage is unavailable. Please try again shortly."}, status=503)
    return wrapped


@require_GET
def home(request):
    return render(request, "home.html", {
        "examples": [
            ("Dallas, TX", "Fort Worth, TX", "33 mi", "Short drive"),
            ("Atlanta, GA", "Miami, FL", "664 mi", "One fuel stop"),
            ("Chicago, IL", "Dallas, TX", "969 mi", "Multiple stops"),
        ],
    })


@require_GET
def cities(request):
    prefix = request.GET.get("q", "").strip().upper()
    if len(prefix) < 2:
        return JsonResponse([], safe=False)
    matches = (city for city in catalog()["cities"] if city.startswith(prefix))
    return JsonResponse(list(islice(matches, 12)), safe=False)


@require_GET
@cache_errors
def plan(request):
    try:
        start, finish = (location(request.GET.get(k, "")) for k in ("start", "finish"))
        if start == finish:
            raise ValueError("Choose two different cities.")
        price = Decimal(request.GET.get("initial_price", "0"))
        if not price.is_finite() or not 0 <= price <= 100:
            raise InvalidOperation
    except InvalidOperation:
        return JsonResponse({"error": "initial_price must be between 0 and 100 USD/gal."}, status=400)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    token = hashlib.sha256(f"{start}|{finish}|{price if 'initial_price' in request.GET else None}".encode()).hexdigest()
    data = cache.get(token)
    if data is None:
        try:
            coords, miles = road(start, finish)
        except requests.Timeout:
            return JsonResponse({"error": "Routing timed out."}, status=504)
        except (requests.RequestException, KeyError, IndexError, TypeError):
            return JsonResponse({"error": "Routing service unavailable."}, status=502)
        except ValueError as exc:
            return JsonResponse({"error": str(exc)}, status=422)
        choices = candidates(coords, miles, catalog()["stations"]) if miles > RANGE else []
        try:
            stops, spent = optimize(miles, choices)
        except Gap:
            return JsonResponse({"error": "Insufficient station coverage for 500-mile range.",
                                 "distance_miles": round(miles, 2)}, status=422)
        total = None
        if "initial_price" in request.GET:
            total = money(spent + Decimal(str(min(miles, RANGE) / MPG)) * price)
        data = dict(start=start, finish=finish, initial_price=request.GET.get("initial_price"),
                    distance_miles=round(miles, 2),
                    gallons_used=round(miles / MPG, 3), starting_gallons=RANGE / MPG,
                    total_spent_usd=money(spent), fuel_consumed_cost_usd=total,
                    note="Starts full. Spending excludes existing fuel. City markers are estimates. "
                         "Detours are excluded. Verify station access and range before driving.",
                    stops=stops, route={"type": "LineString", "coordinates": coords})
        cache.set(token, data, 3600)
    url = reverse("map", args=[token])
    return JsonResponse({"map_url": url, **data})


@require_GET
@cache_errors
def route_map(request, token):
    data = cache.get(token)
    if data is None:
        raise Http404("Map expired. Request a new route.")
    return render(request, "map.html", {"data": data})


from decimal import Decimal, ROUND_HALF_UP

RANGE = 500
MPG = 10


class Gap(Exception):
    pass


def money(amount):
    return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def optimize(miles, stations):
    """Sorted stops, fixed route, full starting tank. Keep fuel in miles of range."""
    remaining = RANGE
    previous = 0
    cost = Decimal(0)
    purchases = []
    for i, station in enumerate(stations):
        position = station["mile"]
        remaining -= position - previous
        if remaining < -1e-7:
            raise Gap
        previous = position
        target = min(RANGE, miles - position)
        # Buy only enough to reach a cheaper stop, or as much as useful otherwise.
        for j in range(i + 1, len(stations)):
            distance = stations[j]["mile"] - position
            if distance > target:
                break
            if stations[j]["price"] < station["price"]:
                target = distance
                break
        if target > remaining + 1e-7:
            gallons = (target - remaining) / MPG
            amount = Decimal(str(gallons)) * Decimal(str(station["price"]))
            cost += amount
            purchases.append(dict(station, mile=round(position, 2),
                                  gallons=round(gallons, 4), cost_usd=money(amount)))
            remaining = target
    if miles - previous > remaining + 1e-7:
        raise Gap
    return purchases, cost


# US Fuel Route Planner

A Django assessment project that accepts a start and finish city within the USA, returns a driving route, and calculates cost-effective fuel purchases along that route using the supplied fuel-price CSV.

The vehicle has a 500-mile range and achieves 10 miles per gallon. The API returns route geometry, fuel-stop details, fuel consumption, purchase costs, and a link to an interactive map.

- **Live application:** https://ericonah.online/private/fuel-planner
- **Source:** https://github.com/EricOnah/headless-wordpress-portfolio — application code is in `services/fuel-planner`.
- **Postman collection:** [Fuel.postman_collection.json](Fuel.postman_collection.json)
- **Loom walkthrough:** Add the recording URL before submitting the assessment (maximum five minutes).

## Assignment coverage

| Requirement | Implementation |
| --- | --- |
| Accept start and finish locations within the USA | Validates `City, ST` inputs against a locally generated US city catalog. |
| Return a map of the route and fuel stops | Returns GeoJSON route geometry and a `map_url`; Leaflet displays the route and numbered stops over OpenStreetMap tiles. |
| Choose cost-effective fuel stops | Selects candidate stations near the route and calculates purchases using a cheaper-station-ahead strategy. |
| Respect a maximum range of 500 miles | Tracks available range throughout the trip and rejects routes without sufficient station coverage. |
| Calculate fuel costs at 10 mpg | Returns gallons consumed, purchases at each stop, and total purchase cost. An optional starting-fuel price includes the value of starting fuel consumed. |
| Use the supplied fuel-price file | Builds the local catalog from the committed CSV; the supplied file produces 6,044 distinct stations. |
| Keep external routing calls low | One Valhalla request per uncached city pair, with one OSRM fallback request if Valhalla rejects the distance; route geometry and complete plans are cached for one hour. |
| Demonstrate the API with Postman | Six live-site requests cover a multi-stop trip, map retrieval, repeated-plan consistency, a short trip, city suggestions and rejection of a Canadian origin. |

## Stack and architecture

- Django 6.1.4; Python 3.13 used for local development.
- Valhalla for driving directions and distance, with OSRM as a fallback for its route-distance limit.
- GeoNames city data through `geonamescache`, avoiding external geocoding requests.
- NumPy, Shapely and PyProj for route/station spatial calculations.
- Redis for shared route and map storage in production; file caching for local development without Redis.
- Leaflet and OpenStreetMap for the interactive map.
- A Next.js proxy exposes Django on the existing portfolio domain. The planning and optimization logic lives in Django; WordPress is not involved.

```text
Browser / Postman
    -> Next.js route on ericonah.online
        -> Django API
            -> Local city and station catalog
            -> Redis route/plan cache
            -> Valhalla on a route-cache miss
                -> OSRM only when Valhalla rejects route distance
```

The proxy attaches a server-only `X-Planner-Key` header. Direct Django requests require that header; public requests through the portfolio do not. The application is unlisted, not visitor-authenticated: anyone with the portfolio URL can use the planner and its API.

## Run locally

These commands assume Ubuntu/WSL, Python 3.13, Node.js 24, npm and OpenSSL. No SQL database is required.

From a fresh checkout:

```bash
git clone https://github.com/EricOnah/headless-wordpress-portfolio.git
cd headless-wordpress-portfolio
git checkout develop
npm ci

cd services/fuel-planner
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python prepare.py
.venv/bin/python manage.py test
cd ../..

bash services/fuel-planner/local.sh
```

Open http://127.0.0.1:3011/private/fuel-planner.

Both city inputs offer the same 20 randomly selected supported cities on page load. Refresh for a new selection, or type at least two letters to search the full city catalog. Clearing a field restores the sample options.

Start and Finish are empty on each page load, refresh, and history restoration. Returning through Edit route also starts with empty cities; the optional starting-fuel price is retained in that link.

The launcher starts Django on `127.0.0.1:8011` and Next.js on `127.0.0.1:3011`, generates a temporary shared key, and passes it to both processes. Use this launcher instead of running Next.js alone. Stop it with Ctrl+C. The two ports must be available.

Redis is optional locally. If `REDIS_URL` is already exported, Django uses that Redis instance; otherwise it uses `.cache/`. Secrets are supplied through process environment variables; Django does not automatically load a service-local `.env` file.

To run only Django, export `FUEL_PLANNER_KEY` and start `.venv/bin/python manage.py runserver 127.0.0.1:8011` from this directory. Include the matching `X-Planner-Key` header in every direct API or page request. Use the combined launcher for a browser demonstration without manually supplying headers.

## API

Public base URL: `https://ericonah.online/private/fuel-planner`

Local base URL: `http://127.0.0.1:3011/private/fuel-planner`

### Calculate a route

`GET /api/route`

| Parameter | Required | Description |
| --- | --- | --- |
| `start` | Yes | US city and two-letter state code, for example `Chicago, IL`. |
| `finish` | Yes | Another US city, for example `Dallas, TX`. |
| `initial_price` | No | Starting fuel price in USD/gallon, from 0 to 100. |

```bash
curl --get 'https://ericonah.online/private/fuel-planner/api/route' \
  --data-urlencode 'start=Chicago, IL' \
  --data-urlencode 'finish=Dallas, TX' \
  --data-urlencode 'initial_price=3.20'
```

The response is JSON with these fields:

| Field | Meaning |
| --- | --- |
| `start`, `finish` | Normalized city names. |
| `distance_miles` | Driving distance returned by the routing service, converted to miles. |
| `gallons_used` | Route distance divided by 10 mpg. |
| `starting_gallons` | 50 gallons, representing a full starting tank. |
| `total_spent_usd` | Sum of fuel purchases made during the journey. |
| `fuel_consumed_cost_usd` | Purchases plus the value of starting fuel consumed; `null` when `initial_price` is omitted. |
| `stops` | Selected purchases, including station identity, address, price per gallon, route mile, gallons purchased, cost, coordinates and approximation flag. |
| `route` | GeoJSON LineString with longitude/latitude coordinates. |
| `map_url` | Same-origin path to the interactive map. Open it on the same hostname as the API. |
| `note` | Summary of the model's assumptions. |

The map remains available while its cached plan exists, normally one hour. Generate the route again if the map has expired or the cache was cleared.

### City suggestions

`GET /api/cities?q=chicago` returns up to 12 matching city names. Queries shorter than two characters return an empty list. Suggestions use the local catalog and make no external API calls.

### Error responses

| Status | Meaning |
| --- | --- |
| `400` | Invalid city, identical endpoints, or invalid starting-fuel price. |
| `404` | Missing/incorrect direct-backend key, disabled proxy configuration, unknown path, or expired map. |
| `422` | Routing cannot produce a usable drive, or the available stations cannot cover a gap within 500 miles. |
| `502` | Routing service failure or failure to reach Django through the proxy. |
| `503` | Route storage connection or write failure. |
| `504` | Routing request timed out. |

Route validation and handled service failures return JSON containing an `error` message. Costs use USD and US gallons.

## Fuel model and optimization

The vehicle starts with a full tank. At 10 mpg, 500 miles of range implies a 50-gallon capacity.

1. Decode the driving route and find candidate station locations within five miles of its geometry.
2. Estimate each candidate's mile position along the route and sort candidates by that position.
3. Track the remaining range as the vehicle advances.
4. At each candidate, look for the first cheaper station reachable within tank capacity. Buy only enough to reach it when additional fuel is needed.
5. If there is no cheaper reachable station, buy enough for up to 500 miles, or only as much as needed to reach the destination.
6. Return an insufficient-coverage error if any required gap exceeds the remaining range.

This minimizes purchase cost within the fixed-route, candidate-station model. It does not compare alternative driving routes or include station detours. Monetary calculations use Python's `Decimal`, with returned currency values rounded to cents; displayed rounded stop costs can differ slightly from the rounded aggregate.

### Starting fuel versus purchases

A journey shorter than 500 miles can require no fuel purchases while still consuming fuel. For example, a 100-mile journey consumes 10 gallons. Its `total_spent_usd` is zero because the starting tank covers it; with `initial_price=3.20`, its `fuel_consumed_cost_usd` is USD 32.00.

For a longer journey, the cost including starting fuel is calculated as:

```text
fuel_consumed_cost_usd = total_spent_usd
                      + min(distance_miles, 500) / 10 * initial_price
```

The assignment does not specify the initial tank level, so the full-tank assumption is explicit in the UI and API response.

## Performance and external requests

`prepare.py` preprocesses the CSV at build time. Each Django process loads the generated catalog once. Shapely's spatial index narrows station/route comparisons before geodesic distance checks.

Two cache layers are used for one hour:

- Driving geometry and distance are cached by city-pair coordinates.
- Complete plans are cached by normalized cities and optional starting-fuel price.

A repeated request uses its cached plan. Changing only `initial_price` can reuse the cached driving geometry. Under normal sequential requests, an uncached city pair makes one Valhalla HTTP request. If Valhalla returns distance-limit error 154, one additional OSRM request retrieves the entire driving route as GeoJSON. Both providers' results use the same route cache, so repeated cached routes make no external routing calls. Disconnected-road errors do not trigger a fallback. Concurrent cache misses can still cause duplicate upstream requests because there is no distributed request lock. OpenStreetMap tile requests and map-library downloads are separate browser requests, not routing API calls.

The assessment uses `https://valhalla1.openstreetmap.de/route` and the [OSRM demo route service](https://project-osrm.org/docs/v5.24.0/api/) as its distance-limit fallback. The observed Valhalla demo limit is 1,500,000 meters between input locations; this is separate from the vehicle's 500-mile fuel range. Availability, rate limits and response time depend on the external demo services. A location in the city catalog does not guarantee a connected drive or sufficient fuel-station coverage. No fixed latency benchmark is claimed.

## Tests and demonstration

From `services/fuel-planner`:

```bash
.venv/bin/python manage.py test
```

The 16 tests cover range boundaries, unreachable stations, cheaper-station purchase decisions, spatial filtering, valid/invalid inputs, route caching, map rendering, city suggestions, direct-backend access checks, storage failures, and the distance-limit fallback. The fallback tests check the two-call limit, geometry conversion, cache reuse and disconnected-route handling. Routing calls are mocked and API tests use an isolated in-memory cache, so the suite needs neither the external routing service nor Redis. A deployed smoke test is still needed to verify actual Redis credentials and external-service connectivity.

Import `Fuel.postman_collection.json` into Postman. Its collection variable `baseUrl` defaults to `https://ericonah.online`; change it to `http://127.0.0.1:3011` for local testing. Run all six requests in collection order: the first request saves `mapPath` and `longPlan` for the map and repeated-plan checks. No backend key is needed through the portfolio proxy.

The collection has 17 assertions covering response statuses, route geometry, fuel consumption, reachable purchases and tank capacity, cost arithmetic, map HTML, repeated-result consistency, suggestions and validation. The repeated-result check does not itself prove a cache hit or enforce a timing threshold. Run the same v2.1 collection from the repository root with Postman's Newman runner:

```bash
npx --yes newman run services/fuel-planner/Fuel.postman_collection.json --timeout-request 40000
```

For the assessment recording:

1. Run Chicago, IL to Dallas, TX; explain the JSON fields and open `map_url`.
2. Run Dallas, TX to Fort Worth, TX to demonstrate a trip covered by the starting tank.
3. Submit Toronto, ON as an origin to demonstrate validation.
4. Repeat a request and explain the cache; Postman's timings show the observed response times.
5. Briefly show `views.py`, `route.py`, `fuel.py` and the tests. Keep the recording within five minutes.

## Deployment

The current setup uses separate Django and Next.js Vercel projects from the same repository. Django's root directory is `services/fuel-planner`. The WSGI entry point is `config.wsgi.application`; the service-local `vercel.json` runs `python prepare.py` after dependencies are installed. The CSV is committed; `catalog.json` is generated during deployment and remains ignored by Git.

| Django environment variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Stable deployment secret; generate independently from the planner key. |
| `FUEL_PLANNER_KEY` | Shared server-only key used by the Next.js proxy. |
| `PLANNER_HOSTS` | Comma-separated Django hostnames, without schemes or paths. |
| `DEBUG` | Set to `0` in production. |
| `REDIS_URL` | Redis connection URL (`redis://` or `rediss://`), required for shared production storage on Vercel. An HTTPS REST URL is not interchangeable. |
| `ROUTER_URL` | Optional alternative Valhalla-compatible route endpoint. |
| `ROUTER_FALLBACK_URL` | Optional OSRM-compatible driving route base URL; defaults to `https://router.project-osrm.org/route/v1/driving`. |

| Next.js environment variable | Purpose |
| --- | --- |
| `FUEL_PLANNER_ORIGIN` | Django's HTTPS origin, without the planner path. |
| `FUEL_PLANNER_KEY` | The same shared key configured in Django. |

Generate each secret separately with `openssl rand -hex 32`. Keep secrets out of Git. Redeploy the relevant project after environment changes. Any backend Deployment Protection must permit the Next.js server requests. Redis is required on Vercel because application files are read-only and temporary instance-local files cannot reliably serve map requests across instances.

## Assumptions and limitations

- Inputs are city/state pairs, not arbitrary street addresses or GPS coordinates.
- Prices are a snapshot from the supplied assessment CSV, not a live fuel-price feed.
- The CSV lacks station coordinates. City-center coordinates are used by default and marked as approximate; only stations with usable coordinates and positive prices enter the catalog. Duplicate station IDs retain the lowest valid supplied price.
- Optional `coordinates.csv` rows with `id,longitude,latitude`, keyed by OPIS ID, provide more accurate station positions. Regenerate the catalog after changing either dataset, invalidate cached plans, and restart/redeploy Django.
- Driving geometry is not rerouted through each station. Detour fuel, exit access, road-side accessibility, reserve fuel and time costs are excluded. Approximate markers can overstate practical station coverage.
- The model optimizes fuel purchases on the selected route; it does not find the globally cheapest route across all possible roads.
- Redis eviction or expiry can invalidate map links before they are revisited.
- The public demo has no per-visitor authentication or application-level rate limiter. The server key protects direct backend access only. Broader use would require traffic controls and an appropriately provisioned routing service.

## Code guide

| File | Responsibility |
| --- | --- |
| `prepare.py` | Transform the CSV and local city data into `catalog.json`. |
| `planner/route.py` | Validate locations, fetch/cache driving routes, and find nearby station candidates. |
| `planner/fuel.py` | Range tracking, purchase optimization and currency calculations. |
| `planner/views.py` | API validation, plan caching, map responses and handled service errors. |
| `planner/tests.py` | Automated fuel, spatial and API regression tests. |
| `config/settings.py` | Django, Redis and environment configuration. |
| `config/gateway.py` | Validate the proxy's shared backend key. |
| `templates/home.html`, `templates/map.html` | Planner form and interactive route map. |
| `../../src/app/private/fuel-planner/[[...path]]/route.ts` | Next.js gateway for the public portfolio URL. |

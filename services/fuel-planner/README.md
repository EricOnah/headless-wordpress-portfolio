# Fuel planner for the headless portfolio

The unlisted page lives at `/private/fuel-planner`. It is absent from the navigation and sends a noindex header. **Anyone with the URL can use it, including its API.** The server key only prevents direct requests to Django. No visitor password is required.

## Run locally in Ubuntu / WSL

Use the portfolio's Node 24 environment. From the repository root run

```bash
nvm use 24
bash services/fuel-planner/local.sh
```

Open [the planner](http://127.0.0.1:3011/private/fuel-planner). Select a suggested trip or type a US city and two-letter state code for each endpoint. Select Plan route and use Edit route to return. Ctrl+C stops both processes. The launcher creates a temporary server key and passes it to Next.js and Django without modifying the portfolio environment files. Use this launcher instead of npm run dev alone. No WordPress changes are required.

For a fresh clone, install the existing portfolio dependencies with npm ci. The fuel-prices-for-be-assessment.csv dataset is included in Git under services/fuel-planner. The Python environment, generated catalog and cache remain ignored by Git. From the repository root run

```bash
cd services/fuel-planner
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python prepare.py
.venv/bin/python manage.py test
cd ../..
```

Run prepare.py again after changing prices or adding coordinates.csv. Restart Django and clear the planner's .cache directory to invalidate previous results. The source folder in Windows is independent from this copy.

## Deployment guide for the owner

The Next.js route handler in src/app/private/fuel-planner/[[...path]]/route.ts serves the planner on the portfolio domain. It forwards only the planner, city search, route and map requests to Django. The browser never needs the backend key. The existing Vercel project and WordPress configuration stay in place. Django needs a separate Python service. The steps below use Render as an example.

### Vercel dataset build

For a separate Django Vercel project, set the root directory to services/fuel-planner. The service-local vercel.json sets the build command to `python prepare.py`, using the committed CSV. Leave the dashboard Build Command override disabled, or set it to the same command. Remove any earlier command that downloads FUEL_CSV_URL. Vercel installs requirements.txt dependencies before this build command.

The generated catalog.json remains ignored by Git and is regenerated for each deployment. To update prices, replace the committed CSV, commit and push it, then redeploy.

### Vercel route storage

Set REDIS_URL in the Django Vercel project's environment variables to the Redis connection string supplied by your provider (`redis://` or `rediss://`, not an HTTPS REST endpoint). Django uses its Redis cache backend when this variable is present. The Redis client is included in requirements.txt. The one-hour route and map cache is shared across function instances; a temporary local directory is not sufficient for reliable map requests.

Redeploy Django after adding or updating REDIS_URL. Without it, the local file cache is used for development; this is not suitable for Vercel's read-only application filesystem. Cache connection or write failures return HTTP 503 with a safe JSON error rather than an HTML server-error page. No Redis credentials belong in Git or browser code. The portfolio Next.js project does not need REDIS_URL.

### 1. Review before pushing

Check git status on develop. Include the Next.js route handler and services/fuel-planner source files in your own commit. Git includes the fuel CSV so builds do not need an external data download. Check automatic deployment settings in both providers before pushing if you want to control release timing. Use a preview first. Only publish the fuel data if you have permission to use it in a publicly accessible demo.

### 2. Configure Django

Create a [Python web service](https://render.com/docs/web-services) for the repository. Use [root directory](https://render.com/docs/monorepo-support) services/fuel-planner and choose the branch you intend to release. Start with one instance so map requests share the local file cache.

The CSV is included in the repository. Generate catalog.json during the build from that committed CSV; no FUEL_CSV_URL is needed. For the Render example, use this build command

```bash
python -m pip install -r requirements.txt && python prepare.py && python manage.py test
```

Expect 6,044 distinct stations with the original file. Use this start command

```bash
gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 40
```

Configure these backend variables through the [service environment settings](https://render.com/docs/configure-environment-variables).

| Variable | Value |
|---|---|
| PYTHON_VERSION | 3.13.18 |
| DJANGO_SECRET_KEY | Generate a fresh value using openssl rand -hex 32 |
| FUEL_PLANNER_KEY | Generate a second independent value using openssl rand -hex 32 |
| PLANNER_HOSTS | Actual Django hostname only, such as your-service.onrender.com |
| DEBUG | 0 |
| ROUTER_URL | Optional Valhalla-compatible /route endpoint for larger traffic |

Use the default TCP health check. HTTP requests without the server key receive 404 by design. Cache entries expire after an hour and can disappear on service restart. For multiple instances use a shared cache.

### 3. Configure the existing Vercel frontend

In [Vercel environment variables](https://vercel.com/docs/environment-variables), set these server-only values in Preview for the testing branch. Do not use NEXT_PUBLIC_ prefixes.

| Variable | Value |
|---|---|
| FUEL_PLANNER_ORIGIN | HTTPS origin of Django, for example https://your-service.onrender.com without a path |
| FUEL_PLANNER_KEY | Same value as FUEL_PLANNER_KEY on Django |

Deploy a new preview after saving variables. The existing Next.js service handles this route. Leave vercel.json and the WordPress URLs unchanged. Missing origin or key disables the route with a 404. Configure the Production scope separately before your own production release.

### 4. Verify and release

- Visit /private/fuel-planner on the preview domain. Confirm no password prompt. Check the X-Robots-Tag response header for noindex. Direct requests to the Django URL should return 404.
- Test Dallas to Fort Worth for zero purchases, Atlanta to Miami for one stop and Chicago to Dallas for multiple stops. Confirm the map loads on the portfolio hostname and Edit route restores the entered cities.
- Import Fuel.postman_collection.json for local tests. Replace http://127.0.0.1:3011 with your preview origin for hosted tests. The returned map_url is a path relative to the portfolio origin.
- For a 502 or 504, check the backend logs, service startup time and routing service availability. For a 404, check environment scope, matching keys and the exact path. A 422 can indicate insufficient route coverage.
- After your checks, release using the existing production branch workflow. To disable the planner, remove FUEL_PLANNER_ORIGIN from the relevant Vercel environment and redeploy. No CMS rollback is required.

## Model and data limitations

A full 50-gallon tank covers 500 miles at 10 mpg. The API reports new purchases in total_spent_usd. Enter initial_price to include the value of starting fuel used in fuel_consumed_cost_usd. The optimizer buys just enough to reach a cheaper station when possible and otherwise fills only as far as useful.

The [Valhalla demo](https://github.com/valhalla/valhalla/blob/master/docs/docs/start/introduction.md) is rate limited. One route request is issued per uncached city pair. Restrict abusive traffic at the frontend and use an appropriate routing service before promoting the demo. Map tiles load separately from OpenStreetMap. City suggestions use local [GeoNames](https://www.geonames.org/) data.

The CSV lacks coordinates. City centers within five miles of the route are approximate markers. For better placement supply coordinates.csv with id,longitude,latitude keyed by OPIS ID. The simulation excludes exit detours, reserves, access constraints and time costs. Verify actual stations before driving.

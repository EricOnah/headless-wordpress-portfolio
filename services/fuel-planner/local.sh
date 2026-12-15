#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
export FUEL_PLANNER_ORIGIN=http://127.0.0.1:8011
export FUEL_PLANNER_KEY="$(openssl rand -hex 32)"
(
  cd services/fuel-planner
  export DEBUG=1
  exec .venv/bin/python manage.py runserver 127.0.0.1:8011
) &
backend=$!
trap 'kill "$backend" 2>/dev/null || true' EXIT
npm run dev -- --hostname 127.0.0.1 --port 3011

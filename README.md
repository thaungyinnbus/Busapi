# MM-Bus Scraper API

FastAPI adapter using the previously observed source fragment endpoint:
`/main/tripResultsFragment`.

## Important verification limits
- Previously observed query keys: `sourceId`, `destId`, `date`, `numSeats`,
  `isForeigner`, `vehicleType`.
- City identifiers and current HTML selectors have NOT been re-verified.
  The API passes `from_city` and `to_city` through as source IDs.
- Parser uses generic selectors and heuristics. `trip_text` is retained.
  A zero-card result does not prove there are no trips.
- In-memory cache is per serverless instance and is not durable/shared.
- Confirm the source site's terms and rate limits before production scraping.

## Local run
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn mmbus.api:app --host 127.0.0.1 --port 8787
```

## Endpoints
- `GET /api/health`
- `GET /api/trips?from_city=Yangon&to_city=Mandalay&date=2026-12-20&seats=1&vehicle_type=express&foreigner=false`
- Add `&refresh=true` to bypass instance cache.
- Interactive docs: `/docs`

## Vercel
Import the GitHub repository into Vercel and deploy a Preview first.
Test `/api/health`, then a known route/date. Do not promote to production
until source identifiers, parser selectors, and returned trip data are verified.
Vercel detects the FastAPI app from `api/index.py` and routes requests to it;
do not add a catch-all rewrite to `/api/index`, which changes the path received
by the application.

## Before production
- API responses contain schedules only; clients must attach a local booking
  URL only after matching the trip to synced local inventory.
- Restrict CORS to the actual frontend origin.
- Confirm current source endpoint, city identifiers and HTML selectors.
- Add shared Redis/Upstash cache and rate limiting.
- Add sanitized HTML fixtures and integration tests.
- Do not log cookies, credentials, or secrets.
# Busapi

from datetime import date
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from mmbus.scraper import search_trips

app = FastAPI(title="MM-Bus Scraper API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["GET"], allow_headers=["*"])

@app.get("/")
async def root():
    return {"service": "mmbus-scraper", "status": "ok", "docs": "/docs"}

@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "mmbus-scraper",
            "source": "MMBusTicket"}

@app.get("/api/trips")
async def trips(from_city: str = Query(..., min_length=2, max_length=100),
                to_city: str = Query(..., min_length=2, max_length=100),
                date_value: str = Query(..., alias="date"),
                seats: int = Query(1, ge=1, le=10),
                is_foreigner: bool = Query(False, alias="foreigner"),
                vehicle_type: str = Query("express", pattern="^(express|small)$"),
                refresh: bool = False):
    try:
        travel_date = date.fromisoformat(date_value).isoformat()
    except ValueError:
        raise HTTPException(422, "date must use YYYY-MM-DD")
    if from_city.strip().casefold() == to_city.strip().casefold():
        raise HTTPException(422, "from_city and to_city must differ")
    try:
        return await search_trips(from_city.strip(), to_city.strip(),
                                  travel_date, seats, refresh,
                                  is_foreigner, vehicle_type)
    except Exception as exc:
        raise HTTPException(502, f"Upstream search failed: {type(exc).__name__}")

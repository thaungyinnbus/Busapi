import hashlib, json, os, re, time
from typing import Any
from urllib.parse import urljoin
import httpx
from bs4 import BeautifulSoup

BASE = os.getenv("MMBUS_SOURCE_BASE", "https://www.mmbusticket.com").rstrip("/")
PATH = os.getenv("MMBUS_FRAGMENT_PATH", "/main/tripResultsFragment")
TIMEOUT = float(os.getenv("SOURCE_TIMEOUT_SECONDS", "25"))
TTL = int(os.getenv("CACHE_TTL_SECONDS", "90"))
CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

def _parse_card(node, raw, index):
    links = []
    for a in node.select("a[href]"):
        u = urljoin(BASE + "/", a.get("href", ""))
        if u.startswith(("http://", "https://")) and u not in links:
            links.append(u)
    def find(patterns):
        for p in patterns:
            m = re.search(p, raw, re.I)
            if m: return m.group(1).strip()
        return None
    departure = find([r"(?:Departure|Depart)\s*[:\-]?\s*([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM)?)",
                      r"\b([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM))\b"])
    arrival = find([r"(?:Arrival|Arrive)\s*[:\-]?\s*([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM)?)"])
    price = find([r"(?:MMK|Ks\.?|Price)\s*[:\-]?\s*([0-9,]+)",
                  r"([0-9,]+)\s*(?:MMK|Ks\.?)"])
    heading = node.find(["h1", "h2", "h3", "h4", "strong"])
    return {
        "trip_id": hashlib.sha1(f"{index}:{raw}".encode()).hexdigest()[:16],
        "operator": " ".join(heading.stripped_strings) if heading else None,
        "departure_time": departure, "arrival": arrival, "duration": None,
        "price_mmk": int(price.replace(",", "")) if price else None,
        "booking_url": links[0] if links else None,
        "trip_text": raw, "source_links": links,
        "field_confidence": "heuristic; verify current source markup"
    }

async def search_trips(from_city, to_city, travel_date, seats, force_refresh=False):
    params = {"sourceId": from_city, "destId": to_city, "date": travel_date,
              "numSeats": seats, "isForeigner": "false", "vehicleType": "express"}
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    now = time.time()
    if not force_refresh and key in CACHE:
        expiry, value = CACHE[key]
        if expiry > now:
            result = dict(value)
            result["cache"] = {"hit": True, "ttl_seconds": int(expiry-now)}
            return result
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; MM-Bus-Trip-Client/1.0)",
                 "Accept": "text/html,application/xhtml+xml", "Referer": BASE + "/"}) as client:
        response = await client.get(BASE + PATH, params=params)
        response.raise_for_status()
    if "html" not in response.headers.get("content-type", "").lower():
        raise RuntimeError("Unexpected upstream content type")
    soup = BeautifulSoup(response.text, "html.parser")
    candidates, seen = [], set()
    selectors = ["[class*='trip-card']", "[class*='trip-item']",
                 "[class*='tripResult']", "[class*='trip-result']",
                 ".result-item", ".trip"]
    for selector in selectors:
        for node in soup.select(selector):
            raw = " ".join(node.stripped_strings)
            sig = raw[:300]
            if len(raw) >= 20 and sig not in seen:
                seen.add(sig)
                candidates.append((node, raw))
    trips = [_parse_card(n, raw, i) for i, (n, raw) in enumerate(candidates, 1)]
    all_text = " ".join(soup.stripped_strings)
    count = re.search(r"(\d+)\s+Trips?\b", all_text, re.I)
    result = {
        "status": "ok", "source": BASE,
        "query": {"from_city": from_city, "to_city": to_city,
                  "date": travel_date, "seats": seats},
        "total_trips": len(trips),
        "source_reported_count": int(count.group(1)) if count else None,
        "trips": trips, "source_http_status": response.status_code,
        "parser_status": "cards_detected" if trips else "unverified_markup_no_trip_cards_detected",
        "cache": {"hit": False, "ttl_seconds": TTL},
        "fetched_at_epoch": int(now),
        "notice": "Heuristic HTML parsing. Verify trip fields and booking links before treating as confirmed."
    }
    CACHE[key] = (now + TTL, result)
    return result

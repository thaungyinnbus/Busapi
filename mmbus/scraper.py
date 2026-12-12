import hashlib, json, os, re, time
from typing import Any
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup

BASE = os.getenv("MMBUS_SOURCE_BASE", "https://www.mmbusticket.com").rstrip("/")
PATH = os.getenv("MMBUS_FRAGMENT_PATH", "/main/tripResultsFragment")
TIMEOUT = float(os.getenv("SOURCE_TIMEOUT_SECONDS", "25"))
TTL = int(os.getenv("CACHE_TTL_SECONDS", "90"))
CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _parse_card(node, raw, index, content_raw=None):
    content_node = node.select_one(".trip-result-content")
    content_text = content_raw or (
        " ".join(content_node.stripped_strings) if content_node else raw
    )

    links = []
    for a in node.select('a[href*="/main/trip/"]'):
        href = a.get("href", "").strip()
        u = urljoin(BASE + "/", href)
        parsed = urlparse(u)

        # Only accept HTTPS booking links from the original source host.
        if (
            parsed.scheme == "https"
            and parsed.netloc.lower() == "www.mmbusticket.com"
            and parsed.path.startswith("/main/trip/")
            and u not in links
        ):
            links.append(u)

    def find(patterns, text):
        for pattern in patterns:
            match = re.search(pattern, text, re.I)
            if match:
                return match.group(1).strip()
        return None

    departure = find([
        r"\b([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM))\s*\(Departs At\)",
        r"\b([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM))\b",
    ], content_text)

    arrival = find([
        r"\b([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM))\s*\(Estimated Arrival\)",
    ], content_text)

    duration = find([
        r"Estimated Duration\s*:\s*([0-9]+\s*Hr(?:\s*[0-9]+\s*Min)?)",
    ], content_text)

    price = find([
        r"\bMMK\s*([0-9,]+)",
        r"\bKs\.?\s*([0-9,]+)",
    ], raw)

    operator_match = re.search(
        r"Estimated Duration\s*:\s*"
        r"[0-9]+\s*Hr(?:\s*[0-9]+\s*Min)?\s+"
        r"(.+?)\s*\|\s*Photos\b",
        content_text,
        re.I,
    )
    operator = operator_match.group(1).strip() if operator_match else None

    provider_booking_url = links[0] if links else None
    provider_trip_id = None
    if provider_booking_url:
        provider_trip_id = urlparse(provider_booking_url).path.removeprefix("/main/trip/").split("/")[0]
        if not provider_trip_id:
            provider_trip_id = None
    trip_key = provider_booking_url or f"{index}:{content_text}"
    trip_id = hashlib.sha1(trip_key.encode()).hexdigest()[:16]

    return {
        "trip_id": trip_id,
        "provider_trip_id": provider_trip_id,
        "operator": operator,
        "departure_time": departure,
        "arrival": arrival,
        "duration": duration,
        "price_mmk": int(price.replace(",", "")) if price else None,
        "booking_url": None,
        "trip_text": content_text,
        "source_links": [],
        "field_confidence": "source-structure-based; verify live values",
    }

async def search_trips(
    from_city, to_city, travel_date, seats, force_refresh=False,
    is_foreigner=False, vehicle_type="express",
):
    params = {"sourceId": from_city, "destId": to_city, "date": travel_date,
              "numSeats": seats, "isForeigner": str(is_foreigner).lower(),
              "vehicleType": vehicle_type}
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

    # One booking link identifies one trip card.
    # Avoid collecting nested partial elements as separate trips.
    candidates = []
    seen_cards = set()
    seen_urls = set()

    for link in soup.select('a[href*="/main/trip/"]'):
        card = link.find_parent("div", class_="card")
        if card is None or id(card) in seen_cards:
            continue

        content_node = card.select_one(".trip-result-content")
        if content_node is None:
            continue

        href = urljoin(BASE + "/", link.get("href", "").strip())
        parsed = urlparse(href)

        if not (
            parsed.scheme == "https"
            and parsed.netloc.lower() == "www.mmbusticket.com"
            and parsed.path.startswith("/main/trip/")
        ):
            continue

        if href in seen_urls:
            continue

        seen_cards.add(id(card))
        seen_urls.add(href)

        full_text = " ".join(card.stripped_strings)
        content_text = " ".join(content_node.stripped_strings)

        if len(content_text) >= 20:
            candidates.append((card, full_text, content_text))

    trips = [
        _parse_card(node, raw, i, content_raw)
        for i, (node, raw, content_raw) in enumerate(candidates, 1)
    ]

    all_text = " ".join(soup.stripped_strings)
    count = re.search(r"(\d+)\s+Trips?\b", all_text, re.I)
    result = {
        "status": "ok", "source": "MMBusTicket",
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

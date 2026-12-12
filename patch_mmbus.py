from pathlib import Path
from datetime import datetime
import shutil
import sys

api_path = Path("mmbus/api.py")
scraper_path = Path("mmbus/scraper.py")

for p in (api_path, scraper_path):
    if not p.is_file():
        sys.exit(f"STOP: missing file: {p}")

api = api_path.read_text()
scraper = scraper_path.read_text()

# Verify exact source anchors before making any changes.
api_anchor = '''from datetime import date
from fastapi import FastAPI, HTTPException, Query'''

api_old_signature = '''                seats: int = Query(1, ge=1, le=10),
                refresh: bool = False):'''

api_old_call = '''        return await search_trips(from_city.strip(), to_city.strip(),
                                  travel_date, seats, refresh)'''

scraper_start = scraper.find("def _parse_card(")
scraper_end = scraper.find("\nasync def search_trips(", scraper_start)

scraper_old_signature = '''async def search_trips(from_city, to_city, travel_date, seats, force_refresh=False):'''

scraper_old_headers = '        headers={"User-Agent": "Mozilla/5.0 (compatible; MM-Bus-Trip-Client/1.0)",\n                 "Accept": "text/html,application/xhtml+xml", "Referer": BASE + "/"}) as client:'

scraper_old_candidate = '''          card = link.find_parent("div", class_="card")'''

if api_anchor not in api:
    sys.exit("STOP: API import anchor mismatch")
if api_old_signature not in api:
    sys.exit("STOP: API signature anchor mismatch")
if api_old_call not in api:
    sys.exit("STOP: API call anchor mismatch")
if scraper_start < 0 or scraper_end < 0:
    sys.exit("STOP: parser function boundaries not found")
if scraper_old_signature not in scraper:
    sys.exit("STOP: scraper signature anchor mismatch")
if scraper_old_headers not in scraper:
    sys.exit("STOP: HTTP headers anchor mismatch")
if scraper_old_candidate not in scraper:
    sys.exit("STOP: card selector anchor mismatch")

# ---------- API changes ----------
api = api.replace(
    api_anchor,
    '''from datetime import date
from typing import Literal
from fastapi import FastAPI, HTTPException, Query''',
    1
)

api = api.replace(
    api_old_signature,
    '''                seats: int = Query(1, ge=1, le=8),
                foreigner: bool = Query(False),
                vehicle_type: Literal["express", "small"] = Query(
                    "express", alias="vehicleType"
                ),
                refresh: bool = False):''',
    1
)

api = api.replace(
    api_old_call,
    '''        return await search_trips(
            from_city.strip(),
            to_city.strip(),
            travel_date,
            seats,
            refresh,
            foreigner,
            vehicle_type,
        )''',
    1
)

# ---------- Parser extension ----------
new_parser = r'''def _parse_card(node, raw, index, content_raw=None):
    content_node = node.select_one(".trip-result-content")
    content_text = content_raw or (
        " ".join(content_node.stripped_strings) if content_node else raw
    )

    def find(patterns, text):
        for pattern in patterns:
            match = re.search(pattern, text, re.I)
            if match:
                return match.group(1).strip()
        return None

    links = []
    for a in node.select('a[href*="/main/trip/"]'):
        href = a.get("href", "").strip()
        u = urljoin(BASE + "/", href)
        parsed = urlparse(u)

        # Preserve the original query string, including any signature.
        if (
            parsed.scheme == "https"
            and parsed.netloc.lower() == "www.mmbusticket.com"
            and parsed.path.startswith("/main/trip/")
            and u not in links
        ):
            links.append(u)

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

    # Website-compatible DOM fields.
    operator_id = node.get("data-operator-id")

    operator_node = node.select_one(
        ".area-operator-info .mb-2 small"
    )
    operator_name = (
        " ".join(operator_node.stripped_strings)
        if operator_node else operator
    )
    if operator_name:
        operator_name = re.sub(
            r"\s*\|\s*Photos\s*$", "", operator_name
        ).strip()

    logo_node = node.select_one(
        ".area-operator-info img.operator-logo"
    )
    operator_logo_url = None
    if logo_node:
        logo_src = (logo_node.get("src") or "").strip()
        logo_url = urljoin(BASE + "/", logo_src)
        logo_parts = urlparse(logo_url)
        if (
            logo_parts.scheme == "https"
            and logo_parts.netloc.lower() == "res.cloudinary.com"
        ):
            operator_logo_url = logo_url

    departure_node = node.select_one(
        ".trip-result-content-title .lead"
    )
    departure_time = (
        " ".join(departure_node.stripped_strings)
        if departure_node else departure
    )

    bus_type_node = node.select_one(
        ".trip-result-content-title > span.font-weight-bold"
    )
    bus_type = (
        " ".join(bus_type_node.stripped_strings)
        if bus_type_node else None
    )

    schedules = [
        " ".join(el.stripped_strings)
        for el in node.select(".waypoint-schedule")
    ]

    route_node = node.select_one(
        ".area-trip-info > .mt-2 small"
    )
    route = (
        " ".join(route_node.stripped_strings)
        if route_node else None
    )

    duration_node = node.select_one(
        ".area-trip-info .small.text-muted"
    )
    duration_display = (
        " ".join(duration_node.stripped_strings)
        if duration_node else duration
    )

    price_node = node.select_one(
        ".area-action .lead.text-success"
    )
    price_text = (
        " ".join(price_node.stripped_strings)
        if price_node else None
    )

    notes_node = node.select_one(".card-footer .text-muted")
    notes = (
        " ".join(notes_node.stripped_strings)
        if notes_node else ""
    )

    features = [
        " ".join(el.stripped_strings)
        for el in node.select(".operator-tag-seat-selection")
    ]

    booking_url = links[0] if links else None
    trip_key = booking_url or f"{index}:{content_text}"
    trip_id = hashlib.sha1(trip_key.encode()).hexdigest()[:16]

    return {
        # Existing fields retained.
        "trip_id": trip_id,
        "operator": operator,
        "departure_time": departure,
        "arrival": arrival,
        "duration": duration,
        "price_mmk": int(price.replace(",", "")) if price else None,
        "booking_url": booking_url,
        "trip_text": content_text,
        "source_links": links,
        "field_confidence": "source-structure-based; verify live values",

        # Website-compatible fields.
        "operator_id": operator_id,
        "operator_name": operator_name,
        "operator_logo_url": operator_logo_url,
        "departure_schedule": schedules[0] if schedules else "",
        "arrival_schedule": schedules[1] if len(schedules) > 1 else "",
        "bus_type": bus_type,
        "route": route,
        "duration_display": duration_display,
        "price_text": price_text,
        "notes": notes,
        "features": features,
    }
'''

scraper = (
    scraper[:scraper_start]
    + new_parser
    + scraper[scraper_end:]
)

scraper = scraper.replace(
    scraper_old_signature,
    '''async def search_trips(
    from_city, to_city, travel_date, seats,
    force_refresh=False, foreigner=False, vehicle_type="express"
):''',
    1
)

scraper = scraper.replace(
    '''    params = {"sourceId": from_city, "destId": to_city, "date": travel_date,
              "numSeats": seats, "isForeigner": "false", "vehicleType": "express"}''',
    '''    if vehicle_type not in ("express", "small"):
        raise ValueError("Unsupported vehicle_type")

    params = {
        "sourceId": from_city,
        "destId": to_city,
        "date": travel_date,
        "numSeats": seats,
        "isForeigner": str(bool(foreigner)).lower(),
        "vehicleType": vehicle_type,
    }''',
    1
)

scraper = scraper.replace(
    scraper_old_headers,
    '''          headers={
              "User-Agent": "Mozilla/5.0 (compatible; MM-Bus-Trip-Client/1.0)",
              "Accept": "text/html,application/xhtml+xml",
              "HX-Request": "true",
              "Referer": BASE + "/",
          }) as client:''',
    1
)

scraper = scraper.replace(
    '''          card = link.find_parent("div", class_="card")''',
    '''          card = link.find_parent(
              "div", class_="trip-result"
          )''',
    1
)

scraper = scraper.replace(
    '''          if card is None or id(card) in seen_cards:
              continue''',
    '''          if (
              card is None
              or not card.has_attr("data-operator-id")
              or id(card) in seen_cards
          ):
              continue''',
    1
)

scraper = scraper.replace(
    '''          "query": {"from_city": from_city, "to_city": to_city,
                    "date": travel_date, "seats": seats},''',
    '''          "query": {
              "from_city": from_city,
              "to_city": to_city,
              "date": travel_date,
              "seats": seats,
              "foreigner": bool(foreigner),
              "vehicle_type": vehicle_type,
          },''',
    1
)

# Final structural checks before writing.
if "HX-Request" not in scraper:
    sys.exit("STOP: HX header patch verification failed")
if '"operator_logo_url"' not in scraper:
    sys.exit("STOP: parser field patch verification failed")
if '"vehicle_type": vehicle_type' not in scraper:
    sys.exit("STOP: query metadata patch verification failed")

# Timestamped backups. Existing files are never overwritten.
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
api_backup = Path(f"mmbus/api.py.backup-{stamp}")
scraper_backup = Path(f"mmbus/scraper.py.backup-{stamp}")

shutil.copy2(api_path, api_backup)
shutil.copy2(scraper_path, scraper_backup)

api_path.write_text(api)
scraper_path.write_text(scraper)

print("PATCH APPLIED")
print("API backup:", api_backup)
print("Scraper backup:", scraper_backup)

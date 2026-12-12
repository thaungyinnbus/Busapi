from pathlib import Path

path = Path("mmbus/scraper.py")
src = path.read_text(encoding="utf-8")

# Add URL parsing without changing other imports.
src = src.replace(
    "from urllib.parse import urljoin",
    "from urllib.parse import urljoin, urlparse",
    1,
)

start = src.index("def _parse_card(")
end = src.index("\nasync def search_trips", start)

new_parser = r'''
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

    operator_matches = re.findall(
        r"\b([A-Z][A-Za-z&'.-]*(?:\s+[A-Z][A-Za-z&'.-]*)*\s+"
        r"(?:Express|Travel|Travels|Transport))\s*\|\s*Photos\b",
        content_text,
    )
    operator = operator_matches[-1].strip() if operator_matches else None

    booking_url = links[0] if links else None
    trip_key = booking_url or f"{index}:{content_text}"
    trip_id = hashlib.sha1(trip_key.encode()).hexdigest()[:16]

    return {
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
    }
'''

src = src[:start] + new_parser + src[end:]

start = src.index("    candidates, seen = [], set()")
end = src.index("\n    all_text =", start)

new_extraction = r'''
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
'''

src = src[:start] + new_extraction + src[end:]

path.write_text(src, encoding="utf-8")
print("Parser patch applied.")

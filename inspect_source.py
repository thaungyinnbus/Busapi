import asyncio
import httpx
from bs4 import BeautifulSoup
from mmbus.scraper import BASE, PATH, TIMEOUT

PARAMS = {
    "sourceId": "Yangon",
    "destId": "Mandalay",
    "date": "2026-12-20",
    "numSeats": "1",
    "isForeigner": "false",
    "vehicleType": "express",
}

async def main():
    async with httpx.AsyncClient(
        timeout=TIMEOUT,
        follow_redirects=True,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "text/html,application/xhtml+xml",
            "Referer": BASE + "/",
        },
    ) as client:
        response = await client.get(BASE + PATH, params=PARAMS)

    print("HTTP:", response.status_code)
    print("CONTENT TYPE:", response.headers.get("content-type"))
    response.raise_for_status()

    with open("source-debug.html", "w", encoding="utf-8") as f:
        f.write(response.text)

    soup = BeautifulSoup(response.text, "html.parser")

    selectors = [
        "[class*='trip-card']",
        "[class*='trip-item']",
        "[class*='tripResult']",
        "[class*='trip-result']",
        ".result-item",
        ".trip",
    ]

    print("\n===== SELECTOR COUNTS =====")
    for selector in selectors:
        nodes = soup.select(selector)
        print(f"\n{selector}: {len(nodes)}")
        for node in nodes[:3]:
            print("TAG:", node.name)
            print("CLASS:", node.get("class"))
            print("ID:", node.get("id"))
            print("TEXT:", " ".join(node.stripped_strings)[:260])

    print("\n===== TRIP LINK ANCESTOR STRUCTURE =====")
    links = soup.select('a[href*="/main/trip/"]')
    print("TRIP LINKS:", len(links))

    seen = set()
    for link in links:
        href = link.get("href", "")
        if href in seen:
            continue
        seen.add(href)

        print("\nLINK:", href[:180])
        parent = link
        for level in range(1, 7):
            parent = parent.parent
            if parent is None:
                break
            if not getattr(parent, "name", None):
                continue
            text = " ".join(parent.stripped_strings)
            print(
                f"LEVEL {level}:",
                parent.name,
                "CLASS:", parent.get("class"),
                "ID:", parent.get("id"),
                "TEXT_LENGTH:", len(text),
                "TEXT:", text[:220],
            )

        if len(seen) >= 5:
            break

    print("\nSaved: source-debug.html")

asyncio.run(main())

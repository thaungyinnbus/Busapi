from pathlib import Path

path = Path("mmbus/scraper.py")
src = path.read_text(encoding="utf-8")

start = src.index("    operator_matches = re.findall(")
end = src.index("\n\n    booking_url =", start)

replacement = r'''    operator_match = re.search(
        r"Estimated Duration\s*:\s*"
        r"[0-9]+\s*Hr(?:\s*[0-9]+\s*Min)?\s+"
        r"(.+?)\s*\|\s*Photos\b",
        content_text,
        re.I,
    )
    operator = operator_match.group(1).strip() if operator_match else None'''

src = src[:start] + replacement + src[end:]
path.write_text(src, encoding="utf-8")

print("Operator extraction patch applied.")

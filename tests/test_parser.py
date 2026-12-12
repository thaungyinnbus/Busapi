import pytest
from bs4 import BeautifulSoup
from mmbus.scraper import _parse_card

@pytest.mark.parametrize("duration,operator", [
    ("10 Hr", "Moe Htet Arkar"),
    ("11 Hr", "Shwe Sin Set Kyar - Shwe Sin"),
    ("13 Hr", "Swan New Land"),
    ("12 Hr", "Zay Yar Tun"),
    ("9 Hr 30 Min", "High Class"),
    ("10 Hr", "Shwe Mandalar Express"),
])
def test_operator_extraction(duration, operator):
    content = (
        f"07:30 AM Morning VIP Yangon-Mandalay "
        f"Yangon Dec 20, 07:30 AM (Departs At) "
        f"Mandalay Dec 20, 05:30 PM (Estimated Arrival) "
        f"Estimated Duration : {duration} {operator} | Photos "
        f"Seat Selectable Instant confirmation"
    )

    html = f'''
    <div class="card">
      <div class="trip-result-content">{content}</div>
      <div class="area-action">
        MMK 40,000
        <a href="/main/trip/3-24687-2-0-1?isForeigner=false&integrity=TEST_SIGNATURE">
          Select Trip
        </a>
      </div>
    </div>
    '''

    node = BeautifulSoup(html, "html.parser").select_one(".card")
    result = _parse_card(node, " ".join(node.stripped_strings), 1)

    assert result["operator"] == operator
    assert result["duration"] == duration
    assert result["provider_trip_id"] == "3-24687-2-0-1"
    assert result["booking_url"] is None
    assert result["source_links"] == []

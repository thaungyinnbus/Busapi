from fastapi.testclient import TestClient
from mmbus.api import app
client = TestClient(app)
def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["source"] == "MMBusTicket"
def test_bad_date():
    r = client.get("/api/trips", params={"from_city":"Yangon","to_city":"Mandalay","date":"bad"})
    assert r.status_code == 422
def test_same_city():
    r = client.get("/api/trips", params={"from_city":"Yangon","to_city":"Yangon","date":"2026-12-20"})
    assert r.status_code == 422
def test_invalid_vehicle_type():
    r = client.get("/api/trips", params={
        "from_city":"Yangon","to_city":"Mandalay","date":"2026-12-20","vehicle_type":"unknown"
    })
    assert r.status_code == 422

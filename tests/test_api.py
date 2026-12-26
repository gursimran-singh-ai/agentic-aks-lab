from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_ask_math_route():
    res = client.post("/ask", json={"query": "add 10 25"})
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "math"
    assert "35" in data["result"]


def test_ask_status_route():
    res = client.post("/ask", json={"query": "what is your health status"})
    assert res.status_code == 200
    assert res.json()["intent"] == "status"
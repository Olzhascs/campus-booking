import pytest


@pytest.fixture()
def seeded(client, admin_headers):
    rows = [
        ("B301", "Класс 301", "B", 25, 2),
        ("B302", "Лаборатория 302", "B", 16, 2),
        ("C110", "Переговорная", "C", 8, 1),
    ]
    for code, name, building, capacity, type_id in rows:
        r = client.post("/resources", headers=admin_headers, json={
            "code": code, "name": name, "building": building,
            "floor": 1, "capacity": capacity, "type_id": type_id})
        assert r.status_code == 201
    return admin_headers


def test_filter_by_type_id(client, seeded):
    r = client.get("/resources?type_id=2", headers=seeded)
    assert r.json()["total"] == 2


def test_filter_by_type_name(client, seeded):
    r = client.get("/resources?type_name=lab", headers=seeded)
    assert all(i["type"]["name"] == "lab" for i in r.json()["items"])


def test_filter_min_capacity(client, seeded):
    r = client.get("/resources?min_capacity=20", headers=seeded)
    assert all(i["capacity"] >= 20 for i in r.json()["items"])
    assert r.json()["total"] == 2  # A101 (120) и B301 (25)


def test_filter_capacity_range(client, seeded):
    r = client.get("/resources?min_capacity=10&max_capacity=30", headers=seeded)
    caps = sorted(i["capacity"] for i in r.json()["items"])
    assert caps == [16, 25]


def test_filter_by_building(client, seeded):
    r = client.get("/resources?building=B", headers=seeded)
    assert r.json()["total"] == 2


def test_filter_no_match_returns_empty(client, seeded):
    r = client.get("/resources?min_capacity=9999", headers=seeded)
    assert r.json()["total"] == 0
    assert r.json()["items"] == []


def test_pagination(client, seeded):
    r = client.get("/resources?limit=2", headers=seeded)
    assert len(r.json()["items"]) == 2
    assert r.json()["total"] == 4


def test_invalid_filter_value(client, seeded):
    assert client.get("/resources?min_capacity=abc", headers=seeded).status_code == 422

def test_list_seeded_resource(client, admin_headers):
    r = client.get("/resources", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["code"] == "A101"


def test_get_one(client, admin_headers):
    r = client.get("/resources/1", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["type"]["name"] == "lecture_hall"


def test_get_missing_returns_404(client, admin_headers):
    assert client.get("/resources/9999", headers=admin_headers).status_code == 404


def test_create_duplicate_code_in_same_building(client, admin_headers):
    r = client.post("/resources", headers=admin_headers, json={
        "code": "A101", "name": "Дубль", "building": "A",
        "capacity": 50, "type_id": 1})
    assert r.status_code == 409


def test_create_with_unknown_type(client, admin_headers):
    r = client.post("/resources", headers=admin_headers, json={
        "code": "Q1", "name": "Без типа", "building": "Q",
        "capacity": 10, "type_id": 999})
    assert r.status_code == 400


def test_create_with_invalid_capacity(client, admin_headers):
    r = client.post("/resources", headers=admin_headers, json={
        "code": "Q2", "name": "Нулевая", "building": "Q",
        "capacity": 0, "type_id": 1})
    assert r.status_code == 422


def test_update_resource(client, admin_headers):
    r = client.put("/resources/1", headers=admin_headers, json={"capacity": 150, "name": "Большая 101"})
    assert r.status_code == 200
    assert r.json()["capacity"] == 150
    assert r.json()["name"] == "Большая 101"


def test_update_missing_returns_404(client, admin_headers):
    assert client.put("/resources/9999", headers=admin_headers, json={"capacity": 10}).status_code == 404


def test_delete_resource(client, admin_headers):
    assert client.delete("/resources/1", headers=admin_headers).status_code == 204
    assert client.get("/resources/1", headers=admin_headers).status_code == 404


def test_delete_missing_returns_404(client, admin_headers):
    assert client.delete("/resources/9999", headers=admin_headers).status_code == 404

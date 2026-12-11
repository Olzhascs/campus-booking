def test_student_can_list_resources(client, student_headers):
    assert client.get("/resources", headers=student_headers).status_code == 200


def test_student_cannot_create_resource(client, student_headers):
    r = client.post("/resources", headers=student_headers, json={
        "code": "X1", "name": "Запрещённая", "building": "X",
        "capacity": 10, "type_id": 1})
    assert r.status_code == 403


def test_student_cannot_list_users(client, student_headers):
    assert client.get("/users", headers=student_headers).status_code == 403


def test_admin_can_list_users(client, admin_headers):
    r = client.get("/users", headers=admin_headers)
    assert r.status_code == 200
    assert any(u["email"] == "admin@university.kz" for u in r.json())


def test_admin_can_create_resource(client, admin_headers):
    r = client.post("/resources", headers=admin_headers, json={
        "code": "Z9", "name": "Новая аудитория", "building": "Z",
        "floor": 1, "capacity": 30, "type_id": 1})
    assert r.status_code == 201


def test_teacher_can_view_but_not_delete(client, admin_headers):
    client.post("/auth/register", json={
        "email": "t2@university.kz", "full_name": "Препод Второй",
        "password": "Teacher12345", "role": "teacher"})
    token = client.post("/auth/login", json={
        "email": "t2@university.kz", "password": "Teacher12345"}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.get("/resources/1", headers=h).status_code == 200
    assert client.delete("/resources/1", headers=h).status_code == 403


def test_inactive_user_is_blocked(client, admin_headers, student_headers):
    users = client.get("/users", headers=admin_headers).json()
    stud = next(u for u in users if u["email"] == "stud@university.kz")
    r = client.put(f"/users/{stud['id']}", headers=admin_headers, json={"is_active": False})
    assert r.status_code == 200
    assert client.get("/users/me", headers=student_headers).status_code == 403

from tests.conftest import bearer


async def test_users_cannot_see_or_touch_each_others_rows(client, make_user):
    a, b = await make_user(), await make_user()

    r = await client.post("/rest/v1/todos", json={"title": "secret"}, headers=bearer(a))
    assert r.status_code == 201
    todo_id = r.json()[0]["id"]

    assert (await client.get("/rest/v1/todos", headers=bearer(b))).json() == []

    r = await client.patch(f"/rest/v1/todos?id=eq.{todo_id}", json={"done": True}, headers=bearer(b))
    assert r.json() == []

    r = await client.delete(f"/rest/v1/todos?id=eq.{todo_id}", headers=bearer(b))
    assert r.json() == []

    assert len((await client.get("/rest/v1/todos", headers=bearer(a))).json()) == 1


async def test_cannot_forge_ownership(client, make_user):
    a, b = await make_user(), await make_user()
    b_id = (await client.get("/auth/me", headers=bearer(b))).json()["id"]
    r = await client.post("/rest/v1/todos", json={"title": "x", "user_id": b_id}, headers=bearer(a))
    assert r.status_code == 403


async def test_anonymous_is_rejected(client):
    r = await client.get("/rest/v1/todos")
    assert r.status_code == 401
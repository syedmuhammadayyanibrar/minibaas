from tests.conftest import bearer


async def test_filters_order_limit(client, make_user):
    t = await make_user()
    h = bearer(t)
    rows = [{"title": "a", "done": True}, {"title": "b", "done": False}, {"title": "c", "done": True}]
    assert (await client.post("/rest/v1/todos", json=rows, headers=h)).status_code == 201

    r = await client.get("/rest/v1/todos?done=eq.true&order=title.desc", headers=h)
    assert [x["title"] for x in r.json()] == ["c", "a"]

    r = await client.get("/rest/v1/todos?order=title.asc&limit=1", headers=h)
    assert [x["title"] for x in r.json()] == ["a"]

    r = await client.get("/rest/v1/todos?title=in.(a,c)&select=title&order=title.asc", headers=h)
    assert r.json() == [{"title": "a"}, {"title": "c"}]


async def test_bad_input_returns_400_not_500(client, make_user):
    h = bearer(await make_user())
    assert (await client.get("/rest/v1/todos?id=eq.abc", headers=h)).status_code == 400
    assert (await client.get("/rest/v1/todos?nope=eq.1", headers=h)).status_code == 400
    assert (await client.get("/rest/v1/todos?done=wat.1", headers=h)).status_code == 400


async def test_sql_injection_attempts(client, make_user):
    h = bearer(await make_user())
    # hostile identifier: rejected by the whitelist
    r = await client.get("/rest/v1/todos", params={"title;drop table todos": "eq.1"}, headers=h)
    assert r.status_code == 400
    # hostile value: harmless, it's just a string parameter
    r = await client.get("/rest/v1/todos", params={"title": "eq.x'; drop table todos;--"}, headers=h)
    assert r.status_code == 200 and r.json() == []
    # the table must still exist
    assert (await client.get("/rest/v1/todos", headers=h)).status_code == 200


async def test_refuses_unfiltered_delete_and_update(client, make_user):
    h = bearer(await make_user())
    assert (await client.delete("/rest/v1/todos", headers=h)).status_code == 400
    assert (await client.patch("/rest/v1/todos", json={"done": True}, headers=h)).status_code == 400
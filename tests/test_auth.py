from tests.conftest import bearer


async def test_signup_login_me(client):
    r = await client.post("/auth/signup", json={"email": "dup@test.com", "password": "password123"})
    assert r.status_code in (201, 409)

    r = await client.post("/auth/login", json={"email": "dup@test.com", "password": "password123"})
    assert r.status_code == 200
    r = await client.get("/auth/me", headers=bearer(r.json()))
    assert r.json()["email"] == "dup@test.com"


async def test_wrong_password(client, make_user):
    t = await make_user()
    me = (await client.get("/auth/me", headers=bearer(t))).json()
    r = await client.post("/auth/login", json={"email": me["email"], "password": "nope-nope-nope"})
    assert r.status_code == 401


async def test_invalid_token_rejected(client):
    r = await client.get("/auth/me", headers={"authorization": "Bearer garbage"})
    assert r.status_code == 401


async def test_refresh_reuse_revokes_family(client, make_user):
    t = await make_user()
    r1 = await client.post("/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r1.status_code == 200
    new = r1.json()

    # replay the OLD token (the attacker scenario)
    r2 = await client.post("/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r2.status_code == 401

    # the legitimately rotated token from the same family must now be dead too
    r3 = await client.post("/auth/refresh", json={"refresh_token": new["refresh_token"]})
    assert r3.status_code == 401
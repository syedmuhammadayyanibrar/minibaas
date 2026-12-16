import uuid

import httpx
import pytest_asyncio

from app import db, schema_cache
from app.main import app


@pytest_asyncio.fixture
async def client():
    # httpx's ASGITransport doesn't run the lifespan, so do setup ourselves.
    await db.connect()
    await schema_cache.load(db.pool)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    await db.disconnect()


@pytest_asyncio.fixture
async def make_user(client):
    async def _make() -> dict:
        email = f"{uuid.uuid4().hex[:10]}@test.com"
        r = await client.post(
            "/auth/signup", json={"email": email, "password": "password123"}
        )
        assert r.status_code == 201, r.text
        return r.json()

    return _make


def bearer(tokens: dict) -> dict:
    return {"authorization": f"Bearer {tokens['access_token']}"}
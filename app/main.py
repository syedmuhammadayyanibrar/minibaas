from contextlib import asynccontextmanager

from fastapi import FastAPI
from app import db

@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.disconnect()

app = FastAPI(title="mini-baas", lifespan = lifespan)
@app.get("/health")
async def health():
    async with db.pool.acquire() as conn:
        return {"db":await conn.fetchval("SELECT 1")}

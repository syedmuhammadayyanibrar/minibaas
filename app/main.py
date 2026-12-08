from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import auth, db, rest, schema_cache


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    await schema_cache.load(db.pool)
    yield
    await db.disconnect()


app = FastAPI(title="mini-baas", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(rest.router)


@app.get("/health")
async def health():
    async with db.pool.acquire() as conn:
        return {"db": await conn.fetchval("SELECT 1")}


@app.get("/tables")
async def list_tables():
    return sorted(schema_cache.tables)
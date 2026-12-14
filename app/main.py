import asyncio
from contextlib import asynccontextmanager
from app import ai
from fastapi import FastAPI

from app import auth, db, realtime, rest, schema_cache
from app.ratelimit import rate_limit_middleware 


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    await schema_cache.load(db.pool)
    listener = asyncio.create_task(realtime.listen_forever(realtime.hub))
    yield
    listener.cancel()
    try:
        await listener
    except asyncio.CancelledError:
        pass
    await db.disconnect()


app = FastAPI(title="mini-baas", lifespan=lifespan)
app.middleware("http")(rate_limit_middleware) 
app.include_router(ai.router)
app.include_router(auth.router)
app.include_router(rest.router)
app.include_router(realtime.router)


@app.get("/health")
async def health():
    async with db.pool.acquire() as conn:
        return {"db": await conn.fetchval("SELECT 1")}


@app.get("/tables")
async def list_tables():
    return sorted(schema_cache.tables)
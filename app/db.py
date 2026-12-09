import asyncpg
import json
from contextlib import asynccontextmanager
from app.config import settings

pool: asyncpg.Pool|None = None

async def connect():
    global pool
    pool = await asyncpg.create_pool(settings.database_url, min_size =1 , max_size=10)


async def disconnect():
    await pool.close()

@asynccontextmanager
async def rls_connection(claims: dict | None):
    """Yield a connection inside a transaction, acting as anon/authenticated.
    
    Everything is transaction-local( the 'true' argument), so nothing leaks to
    the next request that reuses this pooled connection
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            role = "authenticated" if claims else "anon"
            await conn.execute("SELECT set_config('role',$1,true)",role)
            if claims:
                await conn.execute(
                    "SELECT set_config('request.jwt.claim.sub',$1, true)",
                    claims["sub"],
                )
                await conn.execute(
                    "SELECT set_config('request.jwt.claims',$1,true)",
                    json.dumps(claims),
                )

            yield conn
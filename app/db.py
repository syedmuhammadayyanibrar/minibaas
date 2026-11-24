import asyncpg
from app.config import settings

pool: asyncpg.Pool|None = None

async def connect():
    global pool
    pool = await asyncpg.create_pool(settings.database_url, min_size =1 , max_size=10)


async def disconnect():
    await pool.close()
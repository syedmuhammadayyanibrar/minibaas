import asyncio
from pathlib import Path
import asyncpg 
from app.config import settings


MIGRATION_DIR =  Path(__file__).resolve().parent.parent/"migrations"

async def run():
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(
           """CREATE SCHEMA IF NOT EXISTS internal;
            CREATE TABLE IF NOT EXISTS internal.schema_migrations(
                filename text PRIMARY KEY,
                applied_at timestamptz NOT NULL DEFAULT now()
            );
            """
        )
        applied = {
            r["filename"]
            for r in await conn.fetch("SELECT filename FROM internal.schema_migrations")
        }
        for path in sorted(MIGRATION_DIR.glob("*.sql")):
            if path.name in applied:
                continue
            print(f"applying {path.name}")
            async with conn.transaction():
                await conn.execute(path.read_text())
                await conn.execute(
                    "INSERT INTO internal.schemas_migrations (filename) VALUES ($1)",
                    path.name,
                )
        print("migrations up to date")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(run())
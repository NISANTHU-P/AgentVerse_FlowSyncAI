import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

async def main():
    url = "postgresql+asyncpg://postgres:test@localhost:5432/flowsync_test"
    e = create_async_engine(url)
    try:
        async with e.connect() as conn:
            r = await conn.execute(text("SELECT 1"))
            print("DB OK:", r.scalar())
    except Exception as ex:
        print("DB FAIL:", ex)
    await e.dispose()

asyncio.run(main())

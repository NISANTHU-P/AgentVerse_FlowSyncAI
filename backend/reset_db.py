import asyncio
from db.database import engine, Base
from db.models import User, ChatHistory, Project, TaskDelay
from sqlalchemy import text

async def reset_db():
    async with engine.begin() as conn:
        print("Dropping all tables with CASCADE...")
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        print("Creating all tables...")
        await conn.run_sync(Base.metadata.create_all)
    print("Database reset successful.")

if __name__ == "__main__":
    asyncio.run(reset_db())

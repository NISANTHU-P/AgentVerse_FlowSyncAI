import asyncio
import asyncpg
from groq import Groq
import os
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.getenv("DATABASE_URL", "").replace("postgresql+asyncpg://", "postgresql://")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

async def test_db():
    try:
        # Connect to default postgres db first to create flowsync_db if needed
        base_url = DB_URL.rsplit("/", 1)[0] + "/postgres"
        conn = await asyncpg.connect(base_url)
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname='flowsync_db'")
        if not exists:
            await conn.execute("CREATE DATABASE flowsync_db")
            print("[DB] flowsync_db created successfully")
        else:
            print("[DB] flowsync_db already exists")
        await conn.close()

        # Now connect to flowsync_db
        conn = await asyncpg.connect(DB_URL)
        version = await conn.fetchval("SELECT version()")
        print(f"[DB] Connection OK — {version[:40]}")
        await conn.close()
    except Exception as e:
        print(f"[DB] FAILED: {e}")

def test_api():
    try:
        client = Groq(api_key=GOOGLE_API_KEY)
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": "Say 'API OK' only."}],
            max_tokens=10,
        )
        text = resp.choices[0].message.content.strip()
        print(f"[API] Groq OK — response: {text}")
    except Exception as e:
        print(f"[API] FAILED: {e}")

if __name__ == "__main__":
    asyncio.run(test_db())
    test_api()

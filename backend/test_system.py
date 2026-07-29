import asyncio
from core.config import settings
from ai.memory import memory_store
from groq import AsyncGroq

async def main():
    print(f"Loaded API KEY length: {len(settings.GOOGLE_API_KEY) if settings.GOOGLE_API_KEY else 0}")
    print("Testing ChromaDB...")
    try:
        chunks = memory_store.query_memory(user_id="1", query="hello")
        print("ChromaDB returned:", chunks)
    except Exception as e:
        print("ChromaDB Error:", e)

    print("Testing Groq...")
    client = AsyncGroq(api_key=settings.GOOGLE_API_KEY)
    try:
        response = await client.chat.completions.create(
            model=settings.GEMINI_MODEL,
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=10
        )
        print("Groq returned:", response.choices[0].message.content)
    except Exception as e:
        print("Groq Error:", e)

if __name__ == "__main__":
    asyncio.run(main())

import asyncio
from core.config import settings
from groq import AsyncGroq

async def test_groq():
    print(f"Testing Groq API with key starting with: {settings.GOOGLE_API_KEY[:4]}...")
    client = AsyncGroq(api_key=settings.GOOGLE_API_KEY)
    
    try:
        response = await client.chat.completions.create(
            model=settings.GEMINI_MODEL,
            messages=[{"role": "user", "content": "Say 'hello world'"}],
            max_tokens=10
        )
        print("Groq API Connected Successfully!")
        print("Response:", response.choices[0].message.content)
    except Exception as e:
        print("Groq API Error:", e)

if __name__ == "__main__":
    asyncio.run(test_groq())

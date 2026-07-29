from groq import AsyncGroq
from core.config import settings
from .memory import memory_store

client = AsyncGroq(api_key=settings.GOOGLE_API_KEY)

async def generate_chat_response_stream(user_id: str, message: str):
    # Retrieve context from ChromaDB
    context_docs = memory_store.query_memory(str(user_id), message)
    context_str = "\n".join(context_docs)
    
    system_prompt = "You are FlowSync AI, a helpful assistant."
    if context_str:
        system_prompt += f"\n\nContext from previous conversations:\n{context_str}"
        
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": message}
    ]
    
    stream = await client.chat.completions.create(
        model=settings.GEMINI_MODEL,
        messages=messages,
        temperature=0.7,
        max_tokens=1024,
        stream=True
    )
    
    full_response = ""
    async for chunk in stream:
        content = chunk.choices[0].delta.content
        if content:
            full_response += content
            yield content
            
    # Save the interaction to memory
    import uuid
    memory_store.add_memory(str(user_id), str(uuid.uuid4()), f"User: {message}\nAI: {full_response}")

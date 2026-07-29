import json
from groq import AsyncGroq
from core.config import settings

client = AsyncGroq(api_key=settings.GOOGLE_API_KEY)

class Agent:
    def __init__(self, name: str, role: str, system_prompt: str):
        self.name = name
        self.role = role
        self.system_prompt = system_prompt

    async def execute(self, prompt: str, context: dict = None) -> dict:
        full_system_prompt = f"{self.system_prompt}\n\nYou must return a valid JSON object."
        if context:
            full_system_prompt += f"\n\nContext Context:\n{json.dumps(context)}"

        messages = [
            {"role": "system", "content": full_system_prompt},
            {"role": "user", "content": prompt}
        ]

        try:
            response = await client.chat.completions.create(
                model=settings.GEMINI_MODEL,
                messages=messages,
                temperature=0.2, # Low temperature for more deterministic/logical agent outputs
                response_format={"type": "json_object"}
            )
            
            content = response.choices[0].message.content
            return json.loads(content)
        except Exception as e:
            print(f"Error in {self.name} Agent: {e}")
            return {"error": str(e), "agent": self.name}

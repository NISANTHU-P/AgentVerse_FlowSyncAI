import asyncio, httpx, json, sys

async def check():
    async with httpx.AsyncClient(base_url='http://localhost:8000', timeout=30) as client:
        # Login
        r = await client.post('/api/v1/auth/login', json={'email': 'prince@gmail.com', 'password': 'Test@1234'})
        print(f'Login: {r.status_code}', flush=True)
        if r.status_code != 200:
            print(r.text[:500], flush=True)
            return

        token = r.json()['data']['access_token']

        # AI Health
        h = await client.get('/api/v1/ai/health', headers={'Authorization': f'Bearer {token}'})
        print(f'AI Health: {h.status_code}', flush=True)
        print(json.dumps(h.json(), indent=2), flush=True)

        # AI Run
        t = await client.post('/api/v1/ai/run',
            headers={'Authorization': f'Bearer {token}'},
            json={'request': 'Hi'})
        print(f'AI Run: {t.status_code}', flush=True)
        print(t.text[:1000], flush=True)

asyncio.run(check())

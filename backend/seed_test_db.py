import asyncio
import datetime
import json
from db.database import AsyncSessionLocal
from db.models import Project, User
from sqlalchemy.future import select
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

async def seed_test_project():
    async with AsyncSessionLocal() as db:
        # Check if user exists, else create one
        result = await db.execute(select(User).limit(1))
        user = result.scalar_one_or_none()
        
        if not user:
            user = User(
                username="testuser",
                hashed_password=pwd_context.hash("password")
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
            
        schedule = [
            {"time_block": "Block 1", "task": "Design Landing Page", "duration": "2 hours"},
            {"time_block": "Block 2", "task": "Frontend Development", "duration": "4 hours"},
            {"time_block": "Block 3", "task": "Backend API", "duration": "3 hours"}
        ]
        
        risks = {
            "risks": [
                {"risk": "Dependency on third-party API", "severity": "High", "mitigation": "Mock the API first"},
                {"risk": "Scope creep", "severity": "Medium", "mitigation": "Strict feature freeze"}
            ]
        }
        
        test_proj = Project(
            user_id=user.id,
            name="Test E-commerce Platform",
            description="Auto-Scheduled Goal",
            is_completed=False,
            deadline=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=2),
            schedule_data=json.dumps(schedule),
            risk_data=json.dumps(risks)
        )
        
        db.add(test_proj)
        await db.commit()
        print("Successfully seeded test project into the database.")

if __name__ == "__main__":
    asyncio.run(seed_test_project())

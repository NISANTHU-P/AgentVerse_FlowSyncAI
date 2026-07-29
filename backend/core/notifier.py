import asyncio
import datetime
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession
from db.database import AsyncSessionLocal
from db.models import Project, User, TaskDelay
import json
import re

# We'll use an in-memory set to keep track of emails we've "sent" so we don't spam.
# In a real app, you'd add an `email_sent` boolean column to the Project table.
notified_projects = set()

async def background_email_notifier():
    """
    Runs continuously and checks for missed deadlines or completed projects
    to simulate sending an email.
    """
    print("[Notifier] Background email notification task started.")
    while True:
        try:
            async with AsyncSessionLocal() as db:
                # Get all active projects
                result = await db.execute(select(Project).join(User, Project.user_id == User.id))
                projects = result.scalars().all()
                
                now = datetime.datetime.now(datetime.timezone.utc)
                
                for proj in projects:
                    # Fetch user email - we'll mock a registered email using their username
                    user_email = f"{proj.user_id}_registered@flowsync.ai"
                    
                    # Case 1: Deadline missed and not completed
                    if proj.deadline and now > proj.deadline and not proj.is_completed:
                        if (proj.id, "missed") not in notified_projects:
                            print(f"\n====================== [EMAIL SENT] ======================")
                            print(f"To: {user_email}")
                            print(f"Subject: URGENT: Project '{proj.name}' deadline missed!")
                            print(f"Body: The deadline for your project was {proj.deadline.strftime('%Y-%m-%d %H:%M')}. Please review it immediately.")
                            print(f"==========================================================\n")
                            notified_projects.add((proj.id, "missed"))
                            
                    # Case 2: Project completed
                    elif proj.is_completed:
                        if (proj.id, "completed") not in notified_projects:
                            print(f"\n====================== [EMAIL SENT] ======================")
                            print(f"To: {user_email}")
                            print(f"Subject: SUCCESS: Project '{proj.name}' is completed!")
                            print(f"Body: Congratulations on marking your project as completed!")
                            print(f"==========================================================\n")
                            notified_projects.add((proj.id, "completed"))
                    
                    # Case 3: Individual Schedule Tasks Missed
                    if not proj.is_completed and proj.schedule_data and proj.created_at:
                        try:
                            schedule = json.loads(proj.schedule_data)
                            current_task_time = proj.created_at
                            for idx, task in enumerate(schedule):
                                if task.get("is_completed"):
                                    continue
                                
                                # Try to parse duration (e.g. "2 hours", "30 mins")
                                duration_str = str(task.get("duration", "1 hour"))
                                hours = 1.0
                                match = re.search(r'(\d+)\s*(hour|hr|h|min|m)', duration_str, re.IGNORECASE)
                                if match:
                                    val = float(match.group(1))
                                    unit = match.group(2).lower()
                                    if unit in ['min', 'm', 'mins']:
                                        hours = val / 60.0
                                    else:
                                        hours = val
                                        
                                task_deadline = current_task_time + datetime.timedelta(hours=hours)
                                
                                if now > task_deadline:
                                    task_key = (proj.id, f"task_missed_{idx}")
                                    if task_key not in notified_projects:
                                        print(f"\n====================== [DELAY DETECTED] ======================")
                                        print(f"To: {user_email}")
                                        print(f"Subject: TASK OVERDUE: '{task.get('task')}' in Project '{proj.name}'")
                                        print(f"Body: The scheduled time period for this task ended at {task_deadline.strftime('%Y-%m-%d %H:%M')}. Logging delay for resolution.")
                                        print(f"==========================================================\n")
                                        notified_projects.add(task_key)
                                        
                                        # Insert TaskDelay record
                                        delay = TaskDelay(
                                            project_id=proj.id,
                                            task_index=idx,
                                            task_name=task.get('task')
                                        )
                                        db.add(delay)
                                        await db.commit()
                                
                                current_task_time = task_deadline
                        except Exception as e:
                            print(f"Error parsing schedule for notifications: {e}")
                            
        except Exception as e:
            print(f"[Notifier Error] {e}")
            
        # Check every 10 seconds for demo purposes (usually 60s or more in production)
        await asyncio.sleep(10)

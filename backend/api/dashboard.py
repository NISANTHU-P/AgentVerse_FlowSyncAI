from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from pydantic import BaseModel
from typing import List, Optional
import datetime

from db.database import get_db
from db.models import User, Project, TaskDelay
from api.auth import get_current_user
from core.config import settings
from groq import AsyncGroq
import json

router = APIRouter()

@router.get("/stats")
async def get_dashboard_stats(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    # Total projects
    result = await db.execute(select(func.count(Project.id)).filter(Project.user_id == current_user.id))
    total_projects = result.scalar() or 0
    
    # Completed projects
    result = await db.execute(select(func.count(Project.id)).filter(Project.user_id == current_user.id, Project.is_completed == True))
    completed_projects = result.scalar() or 0
    
    # AI Agents Count (Static for now as it's an architecture detail)
    ai_agents_count = 18 
    
    # Recent activity (Fetch 5 most recent projects)
    result = await db.execute(select(Project).filter(Project.user_id == current_user.id).order_by(Project.created_at.desc()).limit(5))
    recent_projects = result.scalars().all()
    
    recent_activity = []
    for proj in recent_projects:
        status = "Completed" if proj.is_completed else "Created"
        recent_activity.append({
            "title": f"Project '{proj.name}' was {status}",
            "time": proj.created_at.strftime("%Y-%m-%d %H:%M") if proj.created_at else "Unknown"
        })

    return {
        "totalProjects": total_projects,
        "completedProjects": completed_projects,
        "aiAgentsCount": ai_agents_count,
        "recentActivity": recent_activity
    }

@router.get("/projects")
async def get_projects(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Project).filter(Project.user_id == current_user.id).order_by(Project.created_at.desc()))
    projects = result.scalars().all()
    
    # Get active delays
    active_delays_result = await db.execute(select(TaskDelay).filter(TaskDelay.resolved == False))
    active_delays = active_delays_result.scalars().all()
    delays_by_project = {}
    for d in active_delays:
        if d.project_id not in delays_by_project:
            delays_by_project[d.project_id] = []
        delays_by_project[d.project_id].append({
            "task_index": d.task_index,
            "task_name": d.task_name
        })
    
    return [
        {
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "is_completed": p.is_completed,
            "deadline": p.deadline.isoformat() if p.deadline else None,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "schedule_data": p.schedule_data,
            "risk_data": p.risk_data,
            "active_delays": delays_by_project.get(p.id, [])
        }
        for p in projects
    ]

@router.post("/projects/{project_id}/complete")
async def mark_project_completed(project_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Project).filter(Project.id == project_id, Project.user_id == current_user.id))
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    project.is_completed = True
    await db.commit()
    
    return {"message": "Project marked as completed successfully"}

@router.post("/projects/{project_id}/tasks/{task_index}/complete")
async def complete_project_task(project_id: int, task_index: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Project).filter(Project.id == project_id, Project.user_id == current_user.id))
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    if project.schedule_data:
        try:
            schedule = json.loads(project.schedule_data)
            if 0 <= task_index < len(schedule):
                schedule[task_index]['is_completed'] = True
                project.schedule_data = json.dumps(schedule)
                
                # Check if all tasks in schedule are completed
                all_completed = all(task.get('is_completed', False) for task in schedule)
                if all_completed:
                    project.is_completed = True
                    
                await db.commit()
                return {"message": "Task marked as completed", "project_completed": all_completed}
            else:
                raise HTTPException(status_code=400, detail="Task index out of bounds")
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid schedule data")
            
    raise HTTPException(status_code=400, detail="No schedule found for this project")

class ResolveDelayRequest(BaseModel):
    delay_reason: str
    task_index: int

@router.post("/projects/{project_id}/resolve-delay")
async def resolve_delay(project_id: int, req: ResolveDelayRequest, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    # Get the project
    result = await db.execute(select(Project).filter(Project.id == project_id, Project.user_id == current_user.id))
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Get the delay record
    delay_result = await db.execute(
        select(TaskDelay).filter(
            TaskDelay.project_id == project_id, 
            TaskDelay.task_index == req.task_index,
            TaskDelay.resolved == False
        ).order_by(TaskDelay.created_at.desc())
    )
    delay = delay_result.scalars().first()
    
    if not delay:
        raise HTTPException(status_code=404, detail="Active delay not found for this task")
        
    delay.delay_reason = req.delay_reason
    delay.resolved = True
    
    # Trigger Rescheduling Agent
    groq_client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    prompt = f"""The user was delayed on task '{delay.task_name}' because: "{req.delay_reason}".
Here is their current schedule: {project.schedule_data}

1. Provide a short 1-sentence "prevention_advice" on how to avoid this distraction next time.
2. Provide a new "schedule_data" which pushes the remaining tasks forward appropriately. Do NOT change completed tasks.

Respond ONLY with a valid JSON object matching this schema:
{{
  "prevention_advice": "...",
  "schedule_data": [
    {{"time_block": "...", "task": "...", "duration": "...", "is_completed": true/false}}
  ]
}}"""

    try:
        response = await groq_client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        data = json.loads(response.choices[0].message.content)
        
        delay.prevention_advice = data.get("prevention_advice")
        project.schedule_data = json.dumps(data.get("schedule_data", []))
        
        await db.commit()
        return {"message": "Delay resolved and schedule updated", "advice": delay.prevention_advice}
    except Exception as e:
        await db.commit() # Save the reason even if AI fails
        raise HTTPException(status_code=500, detail=f"Failed to generate reschedule: {e}")

@router.delete("/projects/{project_id}")
async def delete_project(project_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Project).filter(Project.id == project_id, Project.user_id == current_user.id))
    project = result.scalar_one_or_none()
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Delete associated TaskDelays
    await db.execute(TaskDelay.__table__.delete().where(TaskDelay.project_id == project_id))
    
    # Delete project
    await db.delete(project)
    await db.commit()
    
    return {"message": "Project deleted successfully"}

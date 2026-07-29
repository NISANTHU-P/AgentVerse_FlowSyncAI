from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from pydantic import BaseModel
import uuid

from db.database import get_db
from db.models import User, Project, TaskDelay
from api.auth import get_current_user
from ai.memory import memory_store
from core.config import settings
from groq import AsyncGroq
import json
import re

router = APIRouter()
groq_client = AsyncGroq(api_key=settings.GROQ_API_KEY)

class UploadRequest(BaseModel):
    name: str
    description: str
    content: str

class ChatRequest(BaseModel):
    message: str

@router.post("/upload")
async def upload_project(req: UploadRequest, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    # 1. Save metadata to Postgres
    new_project = Project(
        user_id=current_user.id,
        name=req.name,
        description=req.description
    )
    db.add(new_project)
    await db.commit()
    await db.refresh(new_project)

    # 2. Chunk text and save to ChromaDB
    # Simple chunking by paragraphs for the demo
    chunks = [c.strip() for c in req.content.split("\n\n") if len(c.strip()) > 10]
    
    if chunks:
        documents = []
        metadatas = []
        ids = []
        for i, chunk in enumerate(chunks):
            documents.append(chunk)
            metadatas.append({"user_id": str(current_user.id), "project_id": str(new_project.id)})
            ids.append(f"proj_{new_project.id}_chunk_{i}_{uuid.uuid4().hex[:8]}")
        
        memory_store.add_documents(documents=documents, metadatas=metadatas, ids=ids)

    return {"message": "Project uploaded successfully", "project_id": new_project.id, "chunks": len(chunks)}

@router.post("/chat")
async def chat_with_assistant(req: ChatRequest, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    # 1. Retrieve context from ChromaDB
    relevant_chunks = memory_store.query_memory(user_id=str(current_user.id), query=req.message)
    context_text = "\n\n".join(relevant_chunks) if relevant_chunks else "No specific document context found."
    
    # 2. Retrieve actual Projects from PostgreSQL
    result = await db.execute(select(Project).filter(Project.user_id == current_user.id))
    projects = result.scalars().all()
    
    project_context = "User's Current Tracked Projects & Goals:\n"
    if not projects:
        project_context += "No active projects found.\n"
    else:
        for p in projects:
            project_context += f"- Project: {p.name} | Status: {'Completed' if p.is_completed else 'In Progress'} | Due: {p.deadline}\n"
            if p.schedule_data:
                project_context += f"  Schedule: {p.schedule_data}\n"
            if p.risk_data:
                project_context += f"  Risks: {p.risk_data}\n"
    
    # 3. Query Groq
    system_prompt = f"""You are the FlowSync AI Assistant. You help the user understand their projects, goals, and schedules.
Here is the relevant document context uploaded by the user:
---
{context_text}
---

Here is the exact real-time tracking data of their active Projects and Auto-Scheduled Goals:
---
{project_context}
---
Answer the user's question based strictly on this context. 
If the user says something conversational like "ok", "done", "how are you", or "what is my name", respond conversationally in normal text format. Do not use JSON for conversational messages.

CRITICAL - ACTION CAPABILITIES:
You are an Action-Capable Assistant. ONLY if the user explicitly commands you to do a specific supported action (e.g. "delete project X", "reschedule my cleaning project", "run the auto scheduler for Y"), you MUST output ONLY a JSON object to trigger the action. Do not include normal text when outputting an action.
Supported JSON actions:
1. Delete a project: {{"action": "delete_project", "project_id": <ID>}}
2. Create/Run Auto-Scheduler: {{"action": "start_auto_scheduler", "goal": "<the goal they want>"}}
3. Reschedule: {{"action": "reschedule_project", "project_id": <ID>, "reason": "<reason>"}}
"""

    try:
        response = await groq_client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": req.message}
            ],
            max_tokens=500
        )
        ai_message = response.choices[0].message.content
        
        try:
            # Extract JSON if it's wrapped in markdown blocks
            json_str = ai_message
            if "```json" in ai_message:
                json_str = re.search(r'```json\n(.*?)\n```', ai_message, re.DOTALL).group(1)
            elif "{" in ai_message and "}" in ai_message:
                json_str = ai_message[ai_message.find("{"):ai_message.rfind("}")+1]
                
            data = json.loads(json_str)
            if "action" in data:
                action = data["action"]
                
                if action == "delete_project":
                    pid = data.get("project_id")
                    if pid:
                        # Find and delete the project
                        proj_res = await db.execute(select(Project).filter(Project.id == pid, Project.user_id == current_user.id))
                        proj = proj_res.scalar_one_or_none()
                        if proj:
                            await db.execute(TaskDelay.__table__.delete().where(TaskDelay.project_id == pid))
                            await db.delete(proj)
                            await db.commit()
                            return {"response": f"Project '{proj.name}' was successfully deleted.", "frontend_action": "reload"}
                        else:
                            return {"response": "Project not found."}
                            
                elif action == "start_auto_scheduler":
                    return {
                        "response": f"I am switching you to the Auto-Scheduler to plan: '{data.get('goal')}'.",
                        "frontend_action": "start_auto_scheduler", 
                        "goal": data.get("goal")
                    }
                    
                elif action == "reschedule_project":
                    return {
                        "response": "I will run the auto-scheduler to completely reschedule this. I've sent your goal to the Auto-Scheduler tab.",
                        "frontend_action": "start_auto_scheduler",
                        "goal": f"Reschedule project {data.get('project_id')}: {data.get('reason')}"
                    }
        except Exception:
            pass # Not valid JSON, just return normal response

        return {"response": ai_message}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/analytics")
async def get_analytics(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    from sqlalchemy import func
    
    # 1. Total Delays
    result = await db.execute(
        select(TaskDelay)
        .join(Project, TaskDelay.project_id == Project.id)
        .filter(Project.user_id == current_user.id)
        .order_by(TaskDelay.created_at.desc())
    )
    delays = result.scalars().all()
    distractions_logged = len(delays)
    
    # 2. Focus Score (start at 10, subtract 0.5 per delay)
    focus_score = max(1.0, 10.0 - (distractions_logged * 0.5))
    
    # 3. Time Saved (Projects completed * 2.5 hrs)
    result_proj = await db.execute(select(func.count(Project.id)).filter(Project.user_id == current_user.id, Project.is_completed == True))
    completed_projs = result_proj.scalar() or 0
    time_saved = completed_projs * 2.5
    
    # 4. Recent Distractions
    recent = []
    for d in delays[:3]:
        reason = d.delay_reason or "Unknown Delay"
        # Determine color based on index
        colors = ['bg-red-500', 'bg-orange-500', 'bg-yellow-500']
        idx = len(recent) % 3
        recent.append({
            "title": reason,
            "time": d.created_at.strftime("%H:%M") if d.created_at else "",
            "color": colors[idx]
        })
        
    if not recent:
        recent = [{"title": "No distractions yet! Keep it up.", "time": "", "color": "bg-emerald-500"}]
        
    return {
        "metrics": [
            { "label": 'Avg Task Delay', "value": f"{distractions_logged * 1.5} hrs", "color": 'text-orange-400', "border": 'border-orange-500/20', "bg": 'bg-orange-500/10' },
            { "label": 'Distractions Logged', "value": str(distractions_logged), "color": 'text-red-400', "border": 'border-red-500/20', "bg": 'bg-red-500/10' },
            { "label": 'Focus Score', "value": f"{focus_score:.1f}/10", "color": 'text-emerald-400', "border": 'border-emerald-500/20', "bg": 'bg-emerald-500/10' },
            { "label": 'Time Saved by AI', "value": f"{time_saved} hrs", "color": 'text-blue-400', "border": 'border-blue-500/20', "bg": 'bg-blue-500/10' }
        ],
        "recentDistractions": recent,
        "delayAnalysis": {
            "description": "Based on your real-time delay tracking, the AI Orchestrator actively monitors your task completion. Provide reasons for any delays to get custom distraction prevention advice.",
            "prerequisites": 50 if distractions_logged > 0 else 0,
            "distraction": 40 if distractions_logged > 0 else 0,
            "other": 10 if distractions_logged > 0 else 0
        }
    }

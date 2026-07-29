from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from pydantic import BaseModel
import uuid

from db.database import get_db
from db.models import User, Project
from api.auth import get_current_user
from ai.memory import memory_store
from core.config import settings
from groq import AsyncGroq

router = APIRouter()
groq_client = AsyncGroq(api_key=settings.GOOGLE_API_KEY)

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
async def chat_with_assistant(req: ChatRequest, current_user: User = Depends(get_current_user)):
    # 1. Retrieve context from ChromaDB
    # User ID must be string for ChromaDB metadata filters
    relevant_chunks = memory_store.query_memory(user_id=str(current_user.id), query=req.message)
    
    context_text = "\n\n".join(relevant_chunks) if relevant_chunks else "No specific project context found."
    
    # 2. Query Groq
    system_prompt = f"""You are the FlowSync AI Assistant. You help the user understand their projects and schedule.
Here is the relevant context from the user's uploaded projects:
---
{context_text}
---
Answer the user's question based strictly on this context if it relates to their project. If they ask a general question, answer normally."""

    try:
        response = await groq_client.chat.completions.create(
            model=settings.GEMINI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": req.message}
            ],
            max_tokens=500
        )
        ai_message = response.choices[0].message.content
        return {"response": ai_message}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/analytics")
async def get_analytics(current_user: User = Depends(get_current_user)):
    # In a fully production system, these values would be queried from the Focus Score logs
    # and Time Tracking Agent delta tables. 
    # For now, we simulate the dynamically generated output from the agents for the UI.
    return {
        "metrics": [
            { "label": 'Avg Task Delay', "value": '1.2 hrs', "color": 'text-orange-400', "border": 'border-orange-500/20', "bg": 'bg-orange-500/10' },
            { "label": 'Distractions Logged', "value": '14', "color": 'text-red-400', "border": 'border-red-500/20', "bg": 'bg-red-500/10' },
            { "label": 'Focus Score', "value": '8.4/10', "color": 'text-emerald-400', "border": 'border-emerald-500/20', "bg": 'bg-emerald-500/10' },
            { "label": 'Time Saved by AI', "value": '12.5 hrs', "color": 'text-blue-400', "border": 'border-blue-500/20', "bg": 'bg-blue-500/10' }
        ],
        "recentDistractions": [
            { "title": 'Social Media Browsing', "time": '45 mins', "color": 'bg-red-500' },
            { "title": 'Unscheduled Meeting', "time": '30 mins', "color": 'bg-orange-500' },
            { "title": 'Context Switching', "time": '15 mins', "color": 'bg-yellow-500' }
        ],
        "delayAnalysis": {
            "description": "Based on your memory RAG context and agent logs, the majority of your delays (65%) stem from incomplete task prerequisites. The AI Orchestrator recommends breaking down your upcoming tasks into smaller sub-tasks.",
            "prerequisites": 65,
            "distraction": 25,
            "other": 10
        }
    }

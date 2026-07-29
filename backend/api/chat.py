import json
import uuid
import datetime
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from jose import jwt, JWTError
from core.config import settings
from agents.orchestrator import process_user_request
from db.database import get_db, AsyncSessionLocal
from db.models import ChatHistory, Project
from ai.memory import memory_store

router = APIRouter()

async def get_current_user_ws(token: str):
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            return None
        return user_id
    except JWTError:
        return None

@router.websocket("/ws/{token}")
async def websocket_endpoint(websocket: WebSocket, token: str):
    await websocket.accept()
    user_id = await get_current_user_ws(token)
    if not user_id:
        await websocket.send_text('{"type": "agent_event", "status": "failed", "agent": "System", "data": {"error": "Authentication failed"}}')
        await websocket.close()
        return

    try:
        while True:
            data = await websocket.receive_text()
            
            # Save user goal to DB
            async with AsyncSessionLocal() as db:
                user_msg = ChatHistory(user_id=int(user_id), message=data, role="user")
                db.add(user_msg)
                await db.commit()
            
            # Save to AI Memory (Chroma)
            try:
                # Add goal to memory store
                doc_id = f"goal_{uuid.uuid4().hex[:8]}"
                memory_store.add_documents(
                    documents=[f"User Goal for Auto-Scheduler: {data}"],
                    metadatas=[{"user_id": str(user_id), "type": "auto_scheduler_goal"}],
                    ids=[doc_id]
                )
            except Exception as e:
                print(f"Failed to add goal to Chroma: {e}")

            risk_data_json = None
            schedule_data_json = None

            # Generate and stream Agent Events
            async for event_json in process_user_request(data):
                await websocket.send_text(event_json)
                
                # Parse event to intercept risk and schedule data
                try:
                    event = json.loads(event_json)
                    if event.get("type") == "agent_event" and event.get("agent") == "Risk Prediction Agent" and event.get("status") == "Completed":
                        risk_data_json = json.dumps(event.get("data", {}))
                    elif event.get("type") == "final_schedule":
                        schedule_data_json = json.dumps(event.get("schedule", []))
                except Exception as e:
                    pass
            
            # Create a project automatically from this goal
            try:
                async with AsyncSessionLocal() as db:
                    new_proj = Project(
                        user_id=int(user_id),
                        name=data[:50] + "..." if len(data) > 50 else data,
                        description="Auto-Scheduled Goal",
                        is_completed=False,
                        deadline=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7), # Default 7 days, could be extracted by agents
                        schedule_data=schedule_data_json,
                        risk_data=risk_data_json
                    )
                    db.add(new_proj)
                    await db.commit()
            except Exception as e:
                print(f"Failed to create project: {e}")
                
            # Signal end of stream
            await websocket.send_text("[DONE]")
                
    except WebSocketDisconnect:
        print(f"User {user_id} disconnected")


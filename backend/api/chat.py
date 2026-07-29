from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from jose import jwt, JWTError
from core.config import settings
from agents.orchestrator import process_user_request
from db.database import get_db, AsyncSessionLocal
from db.models import ChatHistory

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
            
            # Generate and stream Agent Events
            async for event_json in process_user_request(data):
                await websocket.send_text(event_json)
                
            # Signal end of stream
            await websocket.send_text("[DONE]")
                
    except WebSocketDisconnect:
        print(f"User {user_id} disconnected")

from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.sql import func
from .database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class ChatHistory(Base):
    __tablename__ = "chat_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True, nullable=False)
    message = Column(String, nullable=False)
    role = Column(String, nullable=False) # 'user' or 'ai'
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True, nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    is_completed = Column(Boolean, default=False)
    deadline = Column(DateTime(timezone=True), nullable=True)
    schedule_data = Column(String, nullable=True)
    risk_data = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class TaskDelay(Base):
    __tablename__ = "task_delays"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, index=True, nullable=False)
    task_index = Column(Integer, nullable=False)
    task_name = Column(String, nullable=False)
    delay_reason = Column(String, nullable=True) # None until user provides it
    prevention_advice = Column(String, nullable=True)
    resolved = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

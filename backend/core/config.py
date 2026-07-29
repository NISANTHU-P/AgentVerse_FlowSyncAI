import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "FlowSync AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    ENVIRONMENT: str = "development"

    HOST: str = "0.0.0.0"
    PORT: int = 8001
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:5174,http://localhost:3000"

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres123@localhost:5432/flowsync_db"
    
    SECRET_KEY: str = "flowsync-secret-key-for-development-only-please-change-in-production-00"
    JWT_SECRET: str = "flowsync-jwt-secret-key-for-development-only-please-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    GOOGLE_API_KEY: str = ""
    GEMINI_MODEL: str = "llama3-8b-8192"

    CHROMA_DB_PATH: str = "./chroma_store"
    CHROMA_COLLECTION_NAME: str = "flowsync_memory"
    VECTOR_SEARCH_TOP_K: int = 5

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()

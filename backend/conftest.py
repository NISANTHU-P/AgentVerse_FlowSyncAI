"""
Root-level conftest.py

Sets required environment variables before any app module is imported.
This prevents system env vars (e.g. DEBUG=WARN from Java/Node tooling)
from colliding with the app's Settings model during test collection.
"""
import os
from unittest.mock import AsyncMock

# Override any system-level env vars that would break Settings validation.
# These are set before any app module is imported (collection phase).
os.environ.setdefault("DEBUG", "False")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:test@localhost:5432/flowsync_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-at-least-sixty-four-characters-long-for-testing-only-padding")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-that-is-at-least-sixty-four-characters-long-for-testing-only-padding")
os.environ.setdefault("GOOGLE_API_KEY", "test-google-api-key-for-testing-only")
os.environ.setdefault("ENVIRONMENT", "development")

# Force DEBUG to a valid boolean string regardless of system env
os.environ["DEBUG"] = "False"


def pytest_configure(config):
    """Override FastAPI's get_db dependency globally for all tests.

    Tests that patch app.database.session.get_db with return_value=AsyncMock()
    expect the route to receive a mock session. FastAPI resolves Depends(get_db)
    using the function object bound at import time, so module-level patches
    don't reach the route. Using dependency_overrides ensures the mock is
    injected correctly without modifying any test file.
    """
    # Import lazily to avoid triggering app startup before env vars are set.
    from app.main import app
    from app.database.session import get_db

    async def _mock_get_db():
        """Yield a fresh AsyncMock session for every test request."""
        yield AsyncMock()

    app.dependency_overrides[get_db] = _mock_get_db

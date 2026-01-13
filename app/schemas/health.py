"""Health check schemas."""
from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response."""

    ok: bool


class MeResponse(BaseModel):
    """Current user info response."""

    user_id: str
    organization_id: str | None
    role: str
    full_name: str | None
    email: str | None
    avatar_url: str | None
    organization_name: str | None


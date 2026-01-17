"""FastAPI application main entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.utils.rate_limiter import RateLimitMiddleware, get_rate_limiter
from app.config import settings
from app.routers import (
    health,
    auth,
    organization,
    users,
    locations,
    agents,
    providers,
    patients,
    appointments,
    knowledge_base,
    analytics,
    websocket,
    calls,
    webhooks,
    phone_numbers,
    voices,
    service_types,
    sms,
)

# Create FastAPI app
app = FastAPI(
    title="Dental AI Operations Platform API",
    description="Operational Backend for Multi-tenant Dental AI Operations Platform",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure rate limiting (added before CORS so CORS headers are preserved)
app.add_middleware(
    RateLimitMiddleware,
    rate_limiter=get_rate_limiter(),
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(organization.router)
app.include_router(users.router)
app.include_router(locations.router)
app.include_router(agents.router)
app.include_router(providers.router)
app.include_router(patients.router)
app.include_router(appointments.router)
app.include_router(knowledge_base.router)
app.include_router(analytics.router)
app.include_router(websocket.router)
app.include_router(calls.router)
app.include_router(webhooks.router)
app.include_router(phone_numbers.router)
app.include_router(voices.router)
app.include_router(service_types.router)
app.include_router(sms.router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Dental AI Operations Platform API",
        "docs": "/docs",
        "version": "1.0.0",
    }


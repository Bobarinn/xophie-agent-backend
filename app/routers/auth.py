"""Authentication routes."""
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr
import httpx
from app.config import settings

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    """Login request schema."""
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    """Login response schema."""
    access_token: str
    refresh_token: str
    user_id: str
    email: str


@router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def login(data: LoginRequest):
    """
    Login endpoint - authenticates user with Supabase and returns JWT token.
    
    Use this endpoint to get an access_token for testing other endpoints.
    The access_token should be used in the Authorization header as: Bearer {access_token}
    """
    async with httpx.AsyncClient() as client:
        # Call Supabase Auth API
        auth_url = f"{settings.supabase_url}/auth/v1/token?grant_type=password"
        headers = {
            "apikey": settings.supabase_anon_key,
            "Content-Type": "application/json",
        }
        payload = {
            "email": data.email,
            "password": data.password,
        }

        response = await client.post(auth_url, headers=headers, json=payload)

        if response.status_code != 200:
            error_detail = "Invalid email or password"
            try:
                error_data = response.json()
                error_detail = error_data.get("error_description", error_detail)
            except Exception:
                error_detail = response.text or error_detail
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=error_detail,
            )

        auth_response = response.json()
        
        return LoginResponse(
            access_token=auth_response["access_token"],
            refresh_token=auth_response["refresh_token"],
            user_id=auth_response["user"]["id"],
            email=auth_response["user"]["email"],
        )


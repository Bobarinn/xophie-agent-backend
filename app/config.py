"""Application configuration and environment settings."""
from pydantic_settings import BaseSettings
from typing import List, Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Supabase Configuration
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    # Optional: if not provided, we'll derive JWKS URL from supabase_url
    supabase_jwks_url: Optional[str] = None

    # Optional: OpenAI for embeddings
    openai_api_key: str | None = None

    # Optional: Deepgram for batch transcription
    deepgram_api_key: str | None = None

    # Webhook base URL (for Deepgram callbacks)
    webhook_base_url: str | None = None  # e.g., "https://your-api.com"
    
    # LiveKit configuration (for webhook validation - optional)
    livekit_api_key: str | None = None
    livekit_api_secret: str | None = None

    # Agent API key (for service-to-service authentication)
    agent_api_key: str | None = None  # Set in .env as AGENT_API_KEY

    # AWS S3 configuration (unified for all S3 operations)
    aws_access_key_id: str | None = None  # AWS_ACCESS_KEY_ID
    aws_secret_access_key: str | None = None  # AWS_SECRET_ACCESS_KEY
    aws_region: str = "us-east-1"  # AWS_REGION - default region
    aws_s3_bucket: str | None = None  # AWS_S3_BUCKET - bucket name for all S3 operations

    # Twilio Configuration (account-level credentials)
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    
    # Resend Configuration (for email notifications)
    resend_api_key: str | None = None  # RESEND_API_KEY
    resend_from_email: str | None = None  # RESEND_FROM_EMAIL (e.g., "noreply@yourdomain.com")
    resend_from_name: str = "Dental Office"  # RESEND_FROM_NAME
    
    # Frontend URL (for confirmation links in SMS/email)
    frontend_url: str = "http://localhost:3000"
    
    # Auto-send notifications after appointment creation
    auto_send_appointment_sms: bool = True
    auto_send_appointment_email: bool = True

    # LiveKit Configuration (for SIP trunking)
    livekit_url: str | None = None  # e.g., "https://your-project.livekit.cloud" or "wss://your-project.livekit.cloud"
    livekit_sip_domain: str | None = None  # e.g., "your-project.sip.livekit.cloud" or "sip:your-project.sip.livekit.cloud" (sip: prefix will be auto-removed)

    # Application Configuration
    app_env: str = "development"
    cors_origins: str = "http://localhost:3000"

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_redis_url: str | None = None
    rate_limit_window_seconds: int = 60
    rate_limit_ip_per_minute: int = 120
    rate_limit_user_per_minute: int = 600
    rate_limit_login_ip_per_minute: int = 5
    rate_limit_kb_search_per_minute: int = 20
    rate_limit_kb_upload_per_minute: int = 5
    rate_limit_webhook_ip_per_minute: int = 600
    rate_limit_agent_api_key_per_minute: int = 300
    rate_limit_summary_generate_per_minute: int = 10
    rate_limit_ws_connections_per_minute: int = 10
    rate_limit_ws_messages_per_minute: int = 120

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins from comma-separated string."""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def jwks_url(self) -> str:
        """
        Effective JWKS URL.

        If SUPABASE_JWKS_URL is not set, default to Supabase's JWKS endpoint:
        {SUPABASE_URL}/auth/v1/.well-known/jwks.json
        """
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        # Default Supabase JWKS endpoint
        return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"  # Ignore extra fields in .env file


# Global settings instance
settings = Settings()


"""JWT verification using Supabase JWKS."""
import httpx
import jwt
from typing import Dict, Optional
from datetime import datetime, timedelta
from app.config import settings


class JWKSCache:
    """Cache for JWKS keys with automatic refresh."""

    def __init__(self, jwks_url: str, cache_ttl_minutes: int = 60):
        self.jwks_url = jwks_url
        self.cache_ttl = timedelta(minutes=cache_ttl_minutes)
        self.keys: Dict[str, Dict] = {}
        self.last_fetch: Optional[datetime] = None

    async def get_keys(self) -> Dict[str, Dict]:
        """Get JWKS keys, fetching from cache or remote if needed."""
        now = datetime.utcnow()
        if (
            self.last_fetch is None
            or (now - self.last_fetch) > self.cache_ttl
            or not self.keys
        ):
            await self._fetch_keys()
        return self.keys

    async def _fetch_keys(self):
        """Fetch JWKS from Supabase."""
        async with httpx.AsyncClient() as client:
            response = await client.get(self.jwks_url)
            response.raise_for_status()
            jwks = response.json()
            self.keys = {key["kid"]: key for key in jwks.get("keys", [])}
            self.last_fetch = datetime.utcnow()


# Global JWKS cache instance
_jwks_cache: Optional[JWKSCache] = None


def get_jwks_cache() -> JWKSCache:
    """Get or create JWKS cache instance."""
    global _jwks_cache
    # Always use current settings.jwks_url (in case it changed)
    current_jwks_url = settings.jwks_url
    if _jwks_cache is None or _jwks_cache.jwks_url != current_jwks_url:
        # Create new cache if URL changed or doesn't exist
        _jwks_cache = JWKSCache(current_jwks_url)
    return _jwks_cache


async def verify_jwt(token: str) -> Dict:
    """
    Verify JWT token using Supabase JWKS.

    Returns:
        Decoded token payload (includes 'sub' as user_id)

    Raises:
        jwt.InvalidTokenError: If token is invalid
    """
    # Get JWKS keys
    jwks_cache = get_jwks_cache()
    keys = await jwks_cache.get_keys()

    # Get key ID from token header
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    alg = header.get("alg", "RS256")

    if not kid or kid not in keys:
        raise jwt.InvalidTokenError("Key ID not found in JWKS")

    # Get the public key - handle both RS256 (RSA) and ES256 (Elliptic Curve)
    key_data = keys[kid]
    if alg == "ES256":
        # Elliptic Curve algorithm
        public_key = jwt.algorithms.ECAlgorithm.from_jwk(key_data)
        algorithms = ["ES256"]
    else:
        # RSA algorithm (default)
        public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key_data)
        algorithms = ["RS256"]

    # Verify and decode the token
    payload = jwt.decode(
        token,
        public_key,
        algorithms=algorithms,
        audience="authenticated",
        options={"verify_exp": True},
    )

    return payload


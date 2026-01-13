"""Supabase PostgREST client wrappers."""
import httpx
from typing import Dict, List, Optional, Any
from app.config import settings


class SupabaseClient:
    """Base Supabase PostgREST client."""

    def __init__(self, base_url: str, api_key: str, access_token: Optional[str] = None, timeout: float = 60.0):
        self.base_url = base_url
        self.api_key = api_key
        self.access_token = access_token
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        """Async context manager entry."""
        # Increased timeout for large payloads (embeddings, batch inserts)
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(connect=10.0, read=60.0, write=120.0, pool=10.0))
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._client:
            await self._client.aclose()

    def _get_headers(self) -> Dict[str, str]:
        """Get headers for Supabase requests."""
        headers = {
            "apikey": self.api_key,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        return headers

    async def select(
        self,
        table: str,
        filters: Optional[Dict[str, Any]] = None,
        select: Optional[str] = None,
        order: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[Dict]:
        """Select rows from a table."""
        if not self._client:
            raise RuntimeError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}/rest/v1/{table}"
        headers = self._get_headers()
        params: Dict[str, Any] = {}

        if select:
            params["select"] = select
        if order:
            params["order"] = order
        if limit:
            params["limit"] = limit
        if offset:
            params["offset"] = offset

        # Build filter params
        if filters:
            for key, value in filters.items():
                if isinstance(value, list):
                    params[key] = f"in.({','.join(str(v) for v in value)})"
                else:
                    params[key] = f"eq.{value}"

        response = await self._client.get(url, headers=headers, params=params)
        response.raise_for_status()
        return response.json()

    async def insert(self, table: str, data: Dict | List[Dict]) -> List[Dict]:
        """Insert row(s) into a table."""
        if not self._client:
            raise RuntimeError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}/rest/v1/{table}"
        headers = self._get_headers()

        response = await self._client.post(url, headers=headers, json=data)
        response.raise_for_status()
        return response.json()

    async def delete(
        self, table: str, filters: Dict[str, Any]
    ) -> None:
        """Delete row(s) from a table."""
        if not self._client:
            raise RuntimeError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}/rest/v1/{table}"
        headers = self._get_headers()

        # Build filter params for DELETE
        params: Dict[str, Any] = {}
        if filters:
            for key, value in filters.items():
                if isinstance(value, list):
                    params[key] = f"in.({','.join(str(v) for v in value)})"
                else:
                    params[key] = f"eq.{value}"

        response = await self._client.delete(url, headers=headers, params=params)
        response.raise_for_status()

    async def update(
        self, table: str, filters: Dict[str, Any], data: Dict
    ) -> List[Dict]:
        """Update rows in a table."""
        if not self._client:
            raise RuntimeError("Client not initialized. Use async context manager.")

        url = f"{self.base_url}/rest/v1/{table}"
        headers = self._get_headers()
        params = {key: f"eq.{value}" for key, value in filters.items()}

        response = await self._client.patch(url, headers=headers, json=data, params=params)
        response.raise_for_status()
        return response.json()

    async def rpc(
        self,
        function_name: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """
        Call a Postgres RPC function via PostgREST.
        
        Args:
            function_name: Name of the Postgres function to call
            params: Function parameters as a dictionary
        
        Returns:
            Function result (could be list, dict, or scalar depending on function)
        """
        if not self._client:
            raise RuntimeError("Client not initialized. Use async context manager.")
        
        url = f"{self.base_url}/rest/v1/rpc/{function_name}"
        headers = self._get_headers()
        
        response = await self._client.post(
            url,
            headers=headers,
            json=params or {},
        )
        response.raise_for_status()
        return response.json()


def get_user_scoped_client(access_token: str) -> SupabaseClient:
    """
    Get Supabase client scoped to user's JWT (RLS enforced).

    Use this for normal CRUD operations.
    """
    return SupabaseClient(
        base_url=settings.supabase_url,
        api_key=settings.supabase_anon_key,
        access_token=access_token,
    )


def get_admin_scoped_client() -> SupabaseClient:
    """
    Get Supabase client with service role (bypasses RLS).

    Use ONLY for privileged server-side tasks (invites, onboarding).
    """
    return SupabaseClient(
        base_url=settings.supabase_url,
        api_key=settings.supabase_service_role_key,
        access_token=settings.supabase_service_role_key,
    )


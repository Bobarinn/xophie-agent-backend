"""Rate limiting utilities and middleware."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from fnmatch import fnmatch
from typing import Any, Iterable, Optional

import jwt
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RateLimitRule:
    name: str
    limit: int
    window_seconds: int
    key_type: str  # "ip" | "user" | "api_key" | "org"


@dataclass(frozen=True)
class RateLimitOutcome:
    limited: bool
    limit: int
    remaining: int
    reset_at: int
    policy_name: str
    key: str


class RateLimitBackend:
    async def incr(self, key: str, ttl_seconds: int) -> int:  # pragma: no cover - interface
        raise NotImplementedError


class InMemoryRateLimitBackend(RateLimitBackend):
    def __init__(self) -> None:
        self._data: dict[str, tuple[int, float]] = {}

    async def incr(self, key: str, ttl_seconds: int) -> int:
        now = time.time()
        count, expires_at = self._data.get(key, (0, now + ttl_seconds))
        if now >= expires_at:
            count = 0
            expires_at = now + ttl_seconds
        count += 1
        self._data[key] = (count, expires_at)
        return count


class RedisRateLimitBackend(RateLimitBackend):
    def __init__(self, redis_url: str) -> None:
        import redis.asyncio as redis

        self._redis = redis.from_url(redis_url, decode_responses=True)

    async def incr(self, key: str, ttl_seconds: int) -> int:
        count = await self._redis.incr(key)
        if count == 1:
            await self._redis.expire(key, ttl_seconds)
        return int(count)


class RateLimiter:
    def __init__(
        self,
        backend: RateLimitBackend,
        default_rules: Iterable[RateLimitRule],
        route_overrides: dict[tuple[str, str], list[RateLimitRule]],
        exempt_paths: Iterable[str],
        enabled: bool = True,
    ) -> None:
        self._backend = backend
        self._default_rules = list(default_rules)
        self._route_overrides = route_overrides
        self._exempt_paths = list(exempt_paths)
        self.enabled = enabled

    async def check_request(self, request: Request) -> Optional[RateLimitOutcome]:
        if not self.enabled:
            return None

        if request.method == "OPTIONS":
            return None

        path = request.url.path
        for pattern in self._exempt_paths:
            if fnmatch(path, pattern):
                return None

        rules = self._get_rules_for_request(request.method, path)
        if not rules:
            return None

        outcomes: list[RateLimitOutcome] = []
        for rule in rules:
            key = self._build_key(rule, request)
            if not key:
                continue
            outcome = await self._apply_rule(rule, key)
            outcomes.append(outcome)
            if outcome.limited:
                return outcome

        if not outcomes:
            return None

        return min(outcomes, key=lambda item: item.remaining)

    async def check_ws(self, rule: RateLimitRule, key: str) -> RateLimitOutcome:
        return await self._apply_rule(rule, key)

    def _get_rules_for_request(self, method: str, path: str) -> list[RateLimitRule]:
        for (route_method, pattern), rules in self._route_overrides.items():
            if route_method != "*" and route_method.upper() != method.upper():
                continue
            if fnmatch(path, pattern):
                return rules
        return self._default_rules

    async def _apply_rule(self, rule: RateLimitRule, key: str) -> RateLimitOutcome:
        bucket = int(time.time() // rule.window_seconds)
        redis_key = f"rl:{rule.name}:{key}:{bucket}"
        count = await self._backend.incr(redis_key, rule.window_seconds)
        remaining = max(rule.limit - count, 0)
        reset_at = int((bucket + 1) * rule.window_seconds)
        limited = count > rule.limit
        return RateLimitOutcome(
            limited=limited,
            limit=rule.limit,
            remaining=remaining,
            reset_at=reset_at,
            policy_name=rule.name,
            key=key,
        )

    def _build_key(self, rule: RateLimitRule, request: Request) -> Optional[str]:
        if rule.key_type == "ip":
            return self._get_client_ip(request)
        if rule.key_type == "api_key":
            api_key = request.headers.get("x-api-key")
            return api_key if api_key else None
        if rule.key_type == "user":
            user_id = self._get_user_id_from_auth(request)
            return user_id if user_id else None
        if rule.key_type == "org":
            org_id = self._get_org_id_from_auth(request)
            return org_id if org_id else None
        return None

    @staticmethod
    def _get_client_ip(request: Request) -> str:
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        if request.client and request.client.host:
            return request.client.host
        return "unknown"

    @staticmethod
    def _get_user_id_from_auth(request: Request) -> Optional[str]:
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return None
        token = auth_header[7:]
        try:
            payload = jwt.decode(token, options={"verify_signature": False})
            return payload.get("sub")
        except Exception:
            return None

    @staticmethod
    def _get_org_id_from_auth(request: Request) -> Optional[str]:
        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return None
        token = auth_header[7:]
        try:
            payload = jwt.decode(token, options={"verify_signature": False})
            return payload.get("organization_id")
        except Exception:
            return None


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, rate_limiter: RateLimiter) -> None:
        super().__init__(app)
        self._rate_limiter = rate_limiter

    async def dispatch(self, request: Request, call_next):
        try:
            outcome = await self._rate_limiter.check_request(request)
        except Exception as exc:
            logger.warning("Rate limiter check failed: %s", exc)
            return await call_next(request)

        if outcome and outcome.limited:
            retry_after = max(outcome.reset_at - int(time.time()), 1)
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(outcome.limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(outcome.reset_at),
                    "X-RateLimit-Policy": outcome.policy_name,
                },
            )

        response = await call_next(request)
        if outcome:
            response.headers["X-RateLimit-Limit"] = str(outcome.limit)
            response.headers["X-RateLimit-Remaining"] = str(outcome.remaining)
            response.headers["X-RateLimit-Reset"] = str(outcome.reset_at)
            response.headers["X-RateLimit-Policy"] = outcome.policy_name
        return response


_rate_limiter: Optional[RateLimiter] = None


def get_rate_limiter() -> RateLimiter:
    global _rate_limiter
    if _rate_limiter is not None:
        return _rate_limiter

    backend: RateLimitBackend
    if settings.rate_limit_redis_url:
        backend = RedisRateLimitBackend(settings.rate_limit_redis_url)
    else:
        backend = InMemoryRateLimitBackend()

    default_rules = [
        RateLimitRule(
            name="ip_default",
            limit=settings.rate_limit_ip_per_minute,
            window_seconds=settings.rate_limit_window_seconds,
            key_type="ip",
        ),
        RateLimitRule(
            name="user_default",
            limit=settings.rate_limit_user_per_minute,
            window_seconds=settings.rate_limit_window_seconds,
            key_type="user",
        ),
    ]

    route_overrides: dict[tuple[str, str], list[RateLimitRule]] = {
        ("POST", "/auth/login"): [
            RateLimitRule(
                name="auth_login_ip",
                limit=settings.rate_limit_login_ip_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="ip",
            )
        ],
        ("POST", "/knowledge-base/search"): [
            RateLimitRule(
                name="kb_search_user",
                limit=settings.rate_limit_kb_search_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="user",
            )
        ],
        ("POST", "/knowledge-base/upload"): [
            RateLimitRule(
                name="kb_upload_user",
                limit=settings.rate_limit_kb_upload_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="user",
            )
        ],
        ("POST", "/calls/create-from-agent"): [
            RateLimitRule(
                name="agent_create_call_api_key",
                limit=settings.rate_limit_agent_api_key_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="api_key",
            )
        ],
        ("POST", "/calls/transcript/rough"): [
            RateLimitRule(
                name="agent_transcript_api_key",
                limit=settings.rate_limit_agent_api_key_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="api_key",
            )
        ],
        ("POST", "/webhooks/livekit"): [
            RateLimitRule(
                name="webhook_livekit_ip",
                limit=settings.rate_limit_webhook_ip_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="ip",
            )
        ],
        ("POST", "/webhooks/deepgram/transcript/*"): [
            RateLimitRule(
                name="webhook_deepgram_ip",
                limit=settings.rate_limit_webhook_ip_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="ip",
            )
        ],
        ("POST", "/webhooks/calls/*/generate-summary"): [
            RateLimitRule(
                name="summary_generate_user",
                limit=settings.rate_limit_summary_generate_per_minute,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="user",
            )
        ],
        ("POST", "/locations"): [
            RateLimitRule(
                name="location_create_user",
                limit=10,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="user",
            )
        ],
        ("POST", "/locations/*/users"): [
            RateLimitRule(
                name="location_assign_user",
                limit=30,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="user",
            )
        ],
        ("GET", "/analytics/organization"): [
            RateLimitRule(
                name="analytics_org_wide",
                limit=20,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="user",
            )
        ],
        ("GET", "/analytics/locations"): [
            RateLimitRule(
                name="analytics_locations",
                limit=20,
                window_seconds=settings.rate_limit_window_seconds,
                key_type="user",
            )
        ],
    }

    exempt_paths = [
        "/docs",
        "/redoc",
        "/openapi.json",
    ]

    _rate_limiter = RateLimiter(
        backend=backend,
        default_rules=default_rules,
        route_overrides=route_overrides,
        exempt_paths=exempt_paths,
        enabled=settings.rate_limit_enabled,
    )
    return _rate_limiter



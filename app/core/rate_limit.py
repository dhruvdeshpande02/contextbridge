from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from app.core.config import settings


def visitor_address(request: Request) -> str:
    """The address to count requests by.

    In production every connection comes from nginx, which puts the visitor's own
    address in X-Real-IP, replacing anything the visitor sent. That header can only
    be trusted because the API port is not open to the internet (docker-compose.yml).
    """
    return request.headers.get("x-real-ip") or get_remote_address(request)


# Redis-backed so limits are shared across api replicas rather than per-process.
# swallow_errors keeps the app serving requests (unlimited) if Redis is briefly
# down, instead of the rate limiter itself becoming an outage.
limiter = Limiter(
    key_func=visitor_address,
    storage_uri=settings.redis_url,
    default_limits=["100/minute"],
    swallow_errors=True,
    enabled=settings.rate_limit_enabled,
)

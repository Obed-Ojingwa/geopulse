"""Rate limiting. Counters live in this process's memory, so limits are per instance."""

import hashlib

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def caller(request: Request) -> str:
    """Count per API key or per login. Behind Render's proxy many users can share one IP."""
    credential = request.headers.get("x-api-key") or request.headers.get("authorization")
    if credential:
        return hashlib.sha256(credential.encode()).hexdigest()
    return get_remote_address(request)


limiter = Limiter(key_func=caller)

V1_LIMIT = "60/minute"
AI_LIMIT = "10/minute"
CREATE_LIMIT = "20/hour"

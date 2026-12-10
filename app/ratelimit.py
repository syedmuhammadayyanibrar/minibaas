import time

import jwt
import redis.asyncio as redis
from fastapi import Request
from fastapi.responses import JSONResponse

from app.config import settings
from app.security import decode_access_token

LUA = """
local key      = KEYS[1]
local capacity = tonumber(ARGV[1])
local rate     = tonumber(ARGV[2])
local now      = tonumber(ARGV[3])

local data   = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(data[1])
local ts     = tonumber(data[2])
if tokens == nil then
    tokens = capacity
    ts = now
end

tokens = math.min(capacity, tokens + (now - ts) * rate)

local allowed = 0
if tokens >= 1 then
    tokens = tokens - 1
    allowed = 1
end

redis.call('HSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, math.ceil(capacity / rate) * 2)
return {allowed, math.floor(tokens)}
"""

_script = None

EXEMPT_PATHS = {"/health", "/docs", "/openapi.json"}


def get_script():
    global _script
    if _script is None:
        client = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=0.25,
            socket_timeout=0.25,
        )
        _script = client.register_script(LUA)
    return _script


def identify(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            return "user:" + decode_access_token(auth[7:])["sub"]
        except jwt.PyJWTError:
            pass
    ip = request.client.host if request.client else "unknown"
    return "ip:" + ip


async def rate_limit_middleware(request: Request, call_next):
    if request.url.path in EXEMPT_PATHS:
        return await call_next(request)
    try:
        allowed, remaining = await get_script()(
            keys=[f"rl:{identify(request)}"],
            args=[settings.rate_limit_capacity, settings.rate_limit_per_sec, time.time()],
        )
    except Exception:
        return await call_next(request)   # fail open if Redis is unavailable

    if not allowed:
        return JSONResponse(
            {"detail": "rate limit exceeded"},
            status_code=429,
            headers={"Retry-After": "1"},
        )
    response = await call_next(request)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    return response
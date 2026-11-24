import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import asyncpg
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field

from app import db
from app.config import settings
from app.security import (
    DUMMY_HASH,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


# ---------- dependencies other modules will reuse ----------

def _decode(creds: HTTPAuthorizationCredentials) -> dict:
    try:
        return decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(401, "invalid or expired token")


async def current_claims(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict:
    if creds is None:
        raise HTTPException(401, "missing bearer token")
    return _decode(creds)


async def optional_claims(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict | None:
    return None if creds is None else _decode(creds)


# ---------- helpers ----------

async def issue_tokens(conn, user_id, email: str, session_id) -> dict:
    refresh = new_refresh_token()
    expires = datetime.now(timezone.utc) + timedelta(seconds=settings.refresh_token_ttl)
    await conn.execute(
        "INSERT INTO auth.refresh_tokens (session_id, token_hash, expires_at) "
        "VALUES ($1, $2, $3)",
        session_id,
        hash_refresh_token(refresh),
        expires,
    )
    return {
        "access_token": create_access_token(str(user_id), email, str(session_id)),
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_ttl,
    }


# ---------- routes ----------

@router.post("/signup", status_code=201)
async def signup(body: SignupRequest):
    # argon2 is deliberately slow and CPU-bound. Run it in a thread so it
    # doesn't block the event loop for every other request.
    pw_hash = await asyncio.to_thread(hash_password, body.password)
    async with db.pool.acquire() as conn:
        async with conn.transaction():
            try:
                user = await conn.fetchrow(
                    "INSERT INTO auth.users (email, password_hash) "
                    "VALUES ($1, $2) RETURNING id, email",
                    body.email.lower(),
                    pw_hash,
                )
            except asyncpg.UniqueViolationError:
                raise HTTPException(409, "email already registered")
            session_id = await conn.fetchval(
                "INSERT INTO auth.sessions (user_id) VALUES ($1) RETURNING id",
                user["id"],
            )
            return await issue_tokens(conn, user["id"], user["email"], session_id)


@router.post("/login")
async def login(body: LoginRequest):
    async with db.pool.acquire() as conn:
        user = await conn.fetchrow(
            "SELECT id, email, password_hash FROM auth.users WHERE email = $1",
            body.email.lower(),
        )
        stored = user["password_hash"] if user else DUMMY_HASH
        ok = await asyncio.to_thread(verify_password, stored, body.password)
        if user is None or not ok:
            raise HTTPException(401, "invalid credentials")

        session_id = await conn.fetchval(
            "INSERT INTO auth.sessions (user_id) VALUES ($1) RETURNING id",
            user["id"],
        )
        return await issue_tokens(conn, user["id"], user["email"], session_id)


@router.post("/refresh")
async def refresh(body: RefreshRequest):
    token_hash = hash_refresh_token(body.refresh_token)
    reuse_detected = False
    result = None

    async with db.pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                SELECT rt.id, rt.used, rt.expires_at, rt.session_id,
                       s.revoked_at, u.id AS user_id, u.email
                FROM auth.refresh_tokens rt
                JOIN auth.sessions s ON s.id = rt.session_id
                JOIN auth.users u    ON u.id = s.user_id
                WHERE rt.token_hash = $1
                FOR UPDATE OF rt
                """,
                token_hash,
            )
            if row is None or row["revoked_at"] is not None:
                raise HTTPException(401, "invalid refresh token")
            if row["expires_at"] < datetime.now(timezone.utc):
                raise HTTPException(401, "refresh token expired")

            if row["used"]:
                # A token we already rotated is being replayed: theft.
                # Kill the whole session (token family).
                await conn.execute(
                    "UPDATE auth.sessions SET revoked_at = now() WHERE id = $1",
                    row["session_id"],
                )
                reuse_detected = True
            else:
                await conn.execute(
                    "UPDATE auth.refresh_tokens SET used = true WHERE id = $1",
                    row["id"],
                )
                result = await issue_tokens(
                    conn, row["user_id"], row["email"], row["session_id"]
                )

    # IMPORTANT: raise AFTER the transaction block has committed.
    # If we raised inside it, the transaction would roll back and the
    # session revocation above would be undone.
    if reuse_detected:
        raise HTTPException(401, "refresh token reuse detected; session revoked")
    return result


@router.post("/logout", status_code=204)
async def logout(claims: dict = Depends(current_claims)):
    async with db.pool.acquire() as conn:
        await conn.execute(
            "UPDATE auth.sessions SET revoked_at = now() WHERE id = $1",
            uuid.UUID(claims["sid"]),
        )


@router.get("/me")
async def me(claims: dict = Depends(current_claims)):
    return {"id": claims["sub"], "email": claims["email"]}
"""Who is calling? Dashboard users send a Supabase JWT, customers send an API key."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.db import SessionLocal
from app.models import ApiKey, Profile

bearer = HTTPBearer(auto_error=False, description="Supabase access token")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    email: str | None
    role: str


# --- Supabase JWT ---


@lru_cache
def jwks_client() -> jwt.PyJWKClient:
    url = f"{get_settings().supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    return jwt.PyJWKClient(url, cache_keys=True, timeout=10)


def decode_token(token: str) -> dict:
    """Verify signature, expiry and audience.

    Newer Supabase projects sign with asymmetric keys (checked against their public JWKS),
    older ones with a shared HS256 secret. Each branch pins its own algorithms, so a token
    cannot choose a weaker check than the key it is verified with.
    """
    settings = get_settings()
    options = {"require": ["exp", "aud", "sub"]}
    if jwt.get_unverified_header(token).get("alg") == "HS256":
        if not settings.supabase_jwt_secret:
            raise jwt.InvalidTokenError("HS256 tokens are not enabled")
        key, algorithms = settings.supabase_jwt_secret, ["HS256"]
    else:
        if not settings.supabase_url:
            raise jwt.InvalidTokenError("no JWKS endpoint configured")
        key, algorithms = jwks_client().get_signing_key_from_jwt(token).key, ["ES256", "RS256"]
    return jwt.decode(token, key, algorithms=algorithms, audience="authenticated", options=options)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> CurrentUser:
    unauthorised = HTTPException(401, "Please sign in again.", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise unauthorised
    try:
        claims = decode_token(credentials.credentials)
        user_id = uuid.UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(503, "The sign-in service cannot be reached. Try again shortly.") from exc
    except (jwt.PyJWTError, ValueError) as exc:
        raise unauthorised from exc

    # A short session of its own: progress streams stay open for minutes and must not hold one.
    with SessionLocal() as db:
        role = db.scalar(select(Profile.role).where(Profile.user_id == user_id))
        if role is None:  # first visit
            try:
                db.execute(insert(Profile).values(user_id=user_id).on_conflict_do_nothing())
                db.commit()
            except IntegrityError as exc:  # the Supabase account was deleted
                raise unauthorised from exc
            role = "user"
    return CurrentUser(user_id, claims.get("email"), role)


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if user.role != "admin":
        raise HTTPException(403, "This view is for administrators.")
    return user


# --- API keys ---


def hash_key(key: str) -> str:
    # Plain SHA-256 is right here: keys are 256 random bits, so there is nothing to brute-force.
    return hashlib.sha256(key.encode()).hexdigest()


def new_api_key() -> str:
    return "gp_" + secrets.token_urlsafe(32)


def get_api_key_owner(key: str | None = Security(api_key_header)) -> uuid.UUID:
    """Return the id of the user who owns a valid, unrevoked key."""
    if key:
        with SessionLocal() as db:
            owner_id = db.scalar(
                update(ApiKey)
                .where(ApiKey.key_hash == hash_key(key), ApiKey.revoked_at.is_(None))
                .values(last_used_at=func.now())
                .returning(ApiKey.owner_id)
            )
            db.commit()
        if owner_id:
            return owner_id
    raise HTTPException(401, "Missing, invalid or revoked API key. Send it in the X-API-Key header.")

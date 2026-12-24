import time
import uuid

import jwt
from fastapi import APIRouter, Depends

from app.auth import CurrentUser, get_current_user
from app.config import get_settings
from app.schemas import DevLogin, MeOut

router = APIRouter(tags=["account"])
dev_router = APIRouter(tags=["account"])


@router.get("/me")
def me(user: CurrentUser = Depends(get_current_user)) -> MeOut:
    return MeOut(user_id=user.id, email=user.email, role=user.role)


@dev_router.post("/auth/dev-login")
def dev_login(body: DevLogin) -> dict[str, str]:
    """Local development only. Issues the same kind of token Supabase would, without a password.

    main.py adds this route only when DEV_LOGIN=true, and config.py refuses to start with
    DEV_LOGIN next to a real Supabase project.
    """
    email = body.email.lower()
    claims = {
        "sub": str(uuid.uuid5(uuid.NAMESPACE_URL, f"geopulse-dev:{email}")),
        "email": email,
        "aud": "authenticated",
        "exp": int(time.time()) + 7 * 24 * 3600,
    }
    return {"access_token": jwt.encode(claims, get_settings().supabase_jwt_secret, algorithm="HS256")}

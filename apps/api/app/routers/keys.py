import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user, hash_key, new_api_key
from app.db import get_db
from app.models import ApiKey
from app.schemas import KeyCreate, KeyCreated, KeyOut

router = APIRouter(prefix="/keys", tags=["api keys"])


@router.post("", status_code=201)
def create_key(
    body: KeyCreate, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> KeyCreated:
    """The full key is in this response only. We keep a hash and cannot show it again."""
    key = new_api_key()
    row = ApiKey(owner_id=user.id, name=body.name, key_hash=hash_key(key), prefix=key[:8])
    db.add(row)
    db.commit()
    db.refresh(row)
    return KeyCreated(key=key, **KeyOut.model_validate(row).model_dump())


@router.get("")
def list_keys(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> list[KeyOut]:
    rows = db.scalars(select(ApiKey).where(ApiKey.owner_id == user.id).order_by(ApiKey.created_at.desc()))
    return [KeyOut.model_validate(r) for r in rows]


@router.delete("/{key_id}", status_code=204)
def revoke_key(key_id: uuid.UUID, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Revoked keys stay listed so there is a record of what existed."""
    row = db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.owner_id == user.id))
    if row is None:
        raise HTTPException(404, "API key not found.")
    if row.revoked_at is None:
        row.revoked_at = func.now()
        db.commit()

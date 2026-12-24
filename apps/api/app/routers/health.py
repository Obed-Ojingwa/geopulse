from fastapi import APIRouter, Response
from sqlalchemy import text

from app.db import SessionLocal

router = APIRouter(tags=["health"])


@router.get("/health")
def health(response: Response) -> dict[str, str]:
    """Always 200 while the process is up, so a database pause does not trigger a restart loop."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "down"
    response.headers["Cache-Control"] = "no-store"
    return {"status": "ok", "db": database}

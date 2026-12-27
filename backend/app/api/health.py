from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import check_db_connection, get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(response: Response, db: Session = Depends(get_db)) -> dict[str, str]:
    """Report API status, database connectivity, and basic service metadata."""
    settings = get_settings()
    db_ok, db_error = check_db_connection(db)

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    payload: dict[str, str] = {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "version": settings.APP_VERSION,
    }
    if db_error:
        payload["database_error"] = db_error
    return payload

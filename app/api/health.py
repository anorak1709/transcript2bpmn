from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from app import storage
from app.db.tenancy import system_session

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process is up. Hosts restart on this, so it checks nothing external."""
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(request: Request, response: Response) -> dict[str, str]:
    """Readiness: every dependency answers. Point an uptime monitor here; 503 means something is down.
    Only the failing component and error type are shown, never details or secrets."""
    checks: dict[str, str] = {}
    try:
        with system_session() as db:  # no tenant data is read: SELECT 1 only
            db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"down ({type(e).__name__})"
    try:
        redis = request.app.state.redis
        await redis.ping()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"down ({type(e).__name__})"
    try:
        storage.check()
        checks["storage"] = "ok"
    except Exception as e:
        checks["storage"] = f"down ({type(e).__name__})"
    ok = all(v == "ok" for v in checks.values())
    response.status_code = 200 if ok else 503
    return {"status": "ok" if ok else "degraded", **checks}

"""Health endpoint reporting PostgreSQL, Redis, and FAISS index readiness."""

from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request) -> dict:
    db_ok = True
    pool = getattr(request.app.state, "db_pool", None)
    if pool is not None:
        try:
            await pool.fetchval("SELECT 1")
        except Exception:
            db_ok = False

    redis_ok = True
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client is not None:
        try:
            await redis_client.ping()
        except Exception:
            redis_ok = False

    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "dependencies": {"postgres": db_ok, "redis": redis_ok},
        "faiss_vectors": request.app.state.faiss_store.total_vectors,
    }

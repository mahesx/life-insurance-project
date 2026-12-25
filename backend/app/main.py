import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import setup_logging
import app.models  # noqa: F401
from app.services.seed_service import seed_reference_registry

settings = get_settings()
setup_logging(settings.debug)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.storage_path  # ensure storage directories exist
    # Ensure tables exist in local dev (production uses Alembic upgrade head in Docker)
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_reference_registry(db)
            logger.info("Reference registry verified (payers, sources, normalized services).")
        finally:
            db.close()
    except Exception as exc:
        logger.error("Startup DB initialization warning: %s", exc)
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "Healthcare Policy Benchmarking & Payment Integrity Platform. "
        "Transforms publicly available payer policy PDFs/HTML into structured, comparable, evidence-backed intelligence."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled API exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check backend logs for diagnostics."},
    )


app.include_router(api_router)


@app.get("/", tags=["System"])
def root():
    return {
        "service": settings.app_name,
        "docs": "/docs",
        "health": "/api/health",
    }

"""OpsNexa Era — FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, incidents, routes
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.core.security import enforce_rate_limit
from app.db.seed import seed_database
from app.db.session import SessionLocal, init_db

settings = get_settings()
configure_logging(debug=settings.DEBUG)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting OpsNexa Era backend...")
    init_db()
    db = SessionLocal()
    try:
        counts = seed_database(db)
        logger.info(f"Seed check completed: {counts}")
    finally:
        db.close()
    yield
    logger.info("Shutting down OpsNexa Era backend.")


app = FastAPI(
    title="OpsNexa Era API",
    description="Stateful Agentic Operations Intelligence — Every signal finds its resolution.",
    version=settings.APP_VERSION,
    lifespan=lifespan,
    dependencies=[Depends(enforce_rate_limit)],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error on {request.method} {request.url.path}: {exc}")
    return JSONResponse(status_code=500, content={"detail": "Internal server error. Reference logged safely."})


app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(incidents.router, prefix=settings.API_V1_PREFIX)
app.include_router(routes.router, prefix=settings.API_V1_PREFIX)


@app.get("/")
def root():
    return {
        "product": settings.APP_NAME,
        "tagline": "Every signal finds its resolution.",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "api": settings.API_V1_PREFIX,
    }

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.core.logging import setup_logging, get_logger
from app.db.init_db import init_db
from app.api.v1.router import api_router
from app.middleware.logging_middleware import LoggingMiddleware
from app.core.exceptions import PTOSException

# Setup logging before anything else
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan context manager.
    Code before 'yield' runs on startup.
    Code after 'yield' runs on shutdown.
    
    This replaces the old @app.on_event("startup") pattern.
    """
    logger.info("PTOS Backend starting up...", version=settings.APP_VERSION)

    # Initialize database (create tables, hypertables, seed admin)
    await init_db()
    logger.info("Database initialized")

    yield  # App is running

    # Shutdown
    logger.info("PTOS Backend shutting down...")
    from app.db.session import engine
    await engine.dispose()


# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Internal Employee Productivity Monitoring System",
    docs_url="/docs" if not settings.is_production else None,  # Hide docs in production
    redoc_url="/redoc" if not settings.is_production else None,
    lifespan=lifespan,
)

# ─── Middleware (order matters — first added = outermost) ─────────────

# CORS — allow frontend to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request logging middleware
app.add_middleware(LoggingMiddleware)


# ─── Global Exception Handler ─────────────────────────────────────────
@app.exception_handler(PTOSException)
async def ptos_exception_handler(request: Request, exc: PTOSException) -> JSONResponse:
    """Convert our custom exceptions to clean HTTP responses."""
    status_map = {
        "AUTH_ERROR": 401,
        "AUTHORIZATION_ERROR": 403,
        "NOT_FOUND": 404,
        "DUPLICATE_ERROR": 409,
        "VALIDATION_ERROR": 422,
        "DB_ERROR": 500,
    }
    status_code = status_map.get(exc.code, 500)
    return JSONResponse(
        status_code=status_code,
        content={"error": exc.code, "message": exc.message},
    )


# ─── Routes ───────────────────────────────────────────────────────────
app.include_router(api_router)


@app.get("/health", tags=["Health"])
async def health_check():
    """
    Health check endpoint for Docker/Kubernetes probes.
    Returns 200 if the API is running.
    """
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/", tags=["Root"])
async def root():
    return {"message": f"PTOS API v{settings.APP_VERSION}", "docs": "/docs"}
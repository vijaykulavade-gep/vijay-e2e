import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config import get_settings
from app.database import check_db_connectivity, init_db
from app.middleware.correlation_id import CorrelationIdMiddleware, get_correlation_id
from app.middleware.rate_limiter import limiter
from app.services.eligibility_client import (
    EligibilityUnavailableError,
    SupplierIneligibleError,
    SupplierNotFoundError,
    close_eligibility_client,
    init_eligibility_client,
)
from app.services.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    InvalidTransitionError,
    NotFoundError,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    from app.observability import setup_logging
    setup_logging(settings)

    init_db(settings.database_url, echo=settings.app_env == "local")
    logger.info("Database connection pool initialized")

    init_eligibility_client()

    yield

    close_eligibility_client()
    logger.info("Application shutting down")


# ---------------------------------------------------------------------------
# Exception-handler helpers
# ---------------------------------------------------------------------------

def _error_body(code: str, message: str, details: dict | None = None) -> dict:
    from datetime import datetime, timezone

    return {
        "code": code,
        "message": message,
        "details": details or {},
        "correlation_id": get_correlation_id(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _setup_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError):
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=_error_body("NOT_FOUND", str(exc)),
        )

    @app.exception_handler(ForbiddenError)
    async def forbidden_handler(request: Request, exc: ForbiddenError):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=_error_body("FORBIDDEN", str(exc)),
        )

    @app.exception_handler(ConflictError)
    async def conflict_handler(request: Request, exc: ConflictError):
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=_error_body(exc.code, str(exc)),
        )

    @app.exception_handler(InvalidTransitionError)
    async def invalid_transition_handler(request: Request, exc: InvalidTransitionError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "INVALID_STATE_TRANSITION",
                str(exc),
                {"from_status": exc.from_status, "to_status": exc.to_status},
            ),
        )

    @app.exception_handler(BusinessRuleError)
    async def business_rule_handler(request: Request, exc: BusinessRuleError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(exc.code, str(exc)),
        )

    @app.exception_handler(SupplierIneligibleError)
    async def supplier_ineligible_handler(request: Request, exc: SupplierIneligibleError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "SUPPLIER_INELIGIBLE",
                str(exc),
                {
                    "supplier_id": str(exc.supplier_id),
                    "blocking_reasons": exc.blocking_reasons,
                },
            ),
        )

    @app.exception_handler(SupplierNotFoundError)
    async def supplier_not_found_handler(request: Request, exc: SupplierNotFoundError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "SUPPLIER_NOT_FOUND",
                str(exc),
                {"supplier_id": str(exc.supplier_id)},
            ),
        )

    @app.exception_handler(EligibilityUnavailableError)
    async def eligibility_unavailable_handler(
        request: Request, exc: EligibilityUnavailableError
    ):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_error_body(
                "ELIGIBILITY_CHECK_UNAVAILABLE",
                "Supplier eligibility service is temporarily unavailable",
                {"reason": exc.reason},
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "VALIDATION_ERROR",
                "Request validation failed",
                {"errors": exc.errors()},
            ),
        )

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
        retry_after = getattr(exc, "retry_after", 60)
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
            content=_error_body(
                "RATE_LIMIT_EXCEEDED",
                "Too many requests — please slow down and retry",
            ),
        )


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Sourcing Event Service",
        version="1.0.0",
        description=(
            "Manages sourcing event lifecycle (RFQ / RFP / Reverse Auction) "
            "with real-time supplier eligibility validation against the Supplier Master Service."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # --- Middleware (order matters: first added = outermost wrapper) ---

    # Correlation ID must be outermost so the ID is set before any other
    # middleware or handler logs or returns an error response.
    app.add_middleware(CorrelationIdMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # SlowAPI rate-limiting middleware + limiter state
    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)

    # --- Exception handlers ---
    _setup_exception_handlers(app)

    # --- Observability (Prometheus + OpenTelemetry) ---
    from app.observability import setup_metrics, setup_tracing

    setup_metrics(app)
    setup_tracing(app, settings)

    # --- Health probes (no auth, no /api/v1 prefix) ---

    @app.get("/health/live", tags=["Health"], include_in_schema=False)
    async def liveness():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["Health"], include_in_schema=False)
    async def readiness():
        if not check_db_connectivity():
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "not_ready", "database": "unreachable"},
            )
        return {"status": "ready", "database": "ok"}

    # --- API routers ---
    from app.routers import audit, awards, bids, events, invitations

    app.include_router(events.router, prefix="/api/v1")
    app.include_router(invitations.router, prefix="/api/v1")
    app.include_router(bids.router, prefix="/api/v1")
    app.include_router(awards.router, prefix="/api/v1")
    app.include_router(audit.router, prefix="/api/v1")

    return app


app = create_app()

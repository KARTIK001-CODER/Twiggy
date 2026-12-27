from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.agent import router as agent_router
from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.eval import router as eval_router
from app.api.health import router as health_router
from app.api.orders import router as orders_router
from app.api.restaurants import router as restaurants_router
from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.db.session import reset_engine
from app.mcp.server import create_authenticated_mcp_app, mcp_server


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Manage MCP session manager lifecycle and database connection cleanup."""
    async with mcp_server.session_manager.run():
        yield
    reset_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    mcp_asgi_app = create_authenticated_mcp_app()
    app = FastAPI(
        title="Twiggy Genie Commerce & MCP API",
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )
    origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainError)
    async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    app.include_router(health_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(eval_router, prefix="/api")
    app.include_router(restaurants_router, prefix="/api")
    app.include_router(cart_router, prefix="/api")
    app.include_router(orders_router, prefix="/api")
    app.include_router(agent_router, prefix="/api")

    # Mount Streamable HTTP MCP endpoint directly at /mcp without 307 redirect
    app.add_route("/mcp", mcp_asgi_app, methods=["GET", "POST", "DELETE"])
    return app


app = create_app()

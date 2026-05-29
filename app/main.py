import logging
import logging.config

from fastapi import FastAPI

from app.config import settings

LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "app.logging_config.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
        },
    },
    "root": {
        "level": settings.LOG_LEVEL,
        "handlers": ["console"],
    },
}

logging.config.dictConfig(LOGGING_CONFIG)


def create_app() -> FastAPI:
    from app.middleware.request_id import RequestIDMiddleware
    from app.routers import shares as shares_router
    from app.routers import sections as sections_router

    app = FastAPI(title="BlueKnight Collaborative Reports API")
    app.add_middleware(RequestIDMiddleware)

    app.include_router(shares_router.router, prefix="/reports", tags=["shares"])
    app.include_router(sections_router.router, prefix="/reports", tags=["sections"])

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()

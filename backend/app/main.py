import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import get_settings
from app.database import SessionLocal
from app.ml.artifacts import ArtifactStatus
from app.ml.predictor import load_models
from app.routers import analytics, auth, ml, tickets

API_PREFIX = "/api/v1"
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Missing models are a supported state: tickets are still created and managed, just without recommendations.
    app.state.predictor, app.state.ml_status = load_models(get_settings().ml_artifacts_dir)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Customer Support Intelligence API", version="0.2.0", lifespan=lifespan)
    app.state.predictor = None
    app.state.ml_status = ArtifactStatus("not_loaded", "The application has not finished starting.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=False,  # auth uses a bearer header, not cookies
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(tickets.router, prefix=API_PREFIX)
    app.include_router(ml.router, prefix=API_PREFIX)
    app.include_router(analytics.router, prefix=API_PREFIX)

    @app.get(f"{API_PREFIX}/health", tags=["health"])
    def health() -> dict:
        db_ok = True
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        return {"status": "ok" if db_ok else "degraded", "database": db_ok}

    return app


app = create_app()

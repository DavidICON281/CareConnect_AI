"""FastAPI application entry point."""

from fastapi import FastAPI

from backend.api.auth_routes import router as auth_router
from backend.api.user_routes import router as user_router
from backend.database import models  # noqa: F401  registers the tables with Base
from backend.database.connection import Base, engine

Base.metadata.create_all(engine)

app = FastAPI(title="CareConnect AI")
app.include_router(auth_router)
app.include_router(user_router)


@app.get("/health")
def health() -> dict:
    """Simple check that the server is running."""
    return {"status": "ok"}
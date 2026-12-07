"""NexaOps FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import get_jwt_secret
from app.database import get_db
from app.routers import (
    auth,
    businesses,
    dashboard,
    operating_hours,
    service_categories,
    services,
    users,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Fail closed at startup when the JWT secret is missing or too weak."""

    get_jwt_secret()
    yield


app = FastAPI(title="NexaOps API", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(businesses.router)
app.include_router(operating_hours.router)
app.include_router(service_categories.router)
app.include_router(services.router)
app.include_router(dashboard.router)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "NexaOps API is running"}


@app.get("/health/db")
def database_health(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1")).scalar_one()
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        )

    return {
        "status": "healthy",
        "database": "connected",
    }

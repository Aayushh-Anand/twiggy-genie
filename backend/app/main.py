
import logging

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db

from app.api.auth import router as auth_router
from app.api.users import router as users_router
from app.api.commerce import router as commerce_router

from app.api.eval import router as eval_router
from app.mcp.server import install_mcp

from app.api.genie import router as genie_router
from app.api.ui import router as ui_router
from app.api.ui_manual import router as ui_manual_router
from app.api.group import router as group_router
from app.api.context import router as context_router

logger = logging.getLogger(__name__)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered food ordering platform "
        "with MCP integration."
    ),
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(commerce_router)
app.include_router(eval_router)
app.include_router(genie_router)
app.include_router(ui_router)
app.include_router(ui_manual_router)
app.include_router(group_router)
app.include_router(context_router)

install_mcp(app)


@app.get("/")
def root():
    return {
        "name": "Twiggy Genie",
        "version": settings.APP_VERSION,
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "twiggy-commerce-api",
    }


@app.get("/health/db")
def database_health(
    db: Session = Depends(get_db),
):
    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except SQLAlchemyError:
        logger.exception(
            "Database health check failed"
        )

        raise HTTPException(
            status_code=503,
            detail="Database connection unavailable",
        )

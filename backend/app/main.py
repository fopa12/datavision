from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.routers import analytics, auth, datasets, forecast, quality, reports, sync
from app.services.analytics import today

app = FastAPI(
    title="DataVision API",
    description="Analyse des ventes, du stock et des clients de Kamershoes Canada, à partir de StockMaster et de ClientFlow",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(sync.router, prefix="/api")
app.include_router(quality.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(forecast.router, prefix="/api")
app.include_router(datasets.router, prefix="/api")
app.include_router(reports.router, prefix="/api")


@app.get("/api/config", tags=["Système"])
async def public_config():
    """Ce que l'interface doit savoir avant la connexion : les ventes sont-elles fictives, et quel jour est-il à Winnipeg ?"""
    return {"practice": settings.practice, "today": today()}


@app.get("/", include_in_schema=False)
async def root():
    return {"application": "DataVision API", "documentation": "/docs", "etat": "/api/health"}


@app.get("/api/health", tags=["Système"])
async def health(session: AsyncSession = Depends(get_session)):
    """Vérifie que l'API répond ET que la base de données est joignable."""
    await session.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}

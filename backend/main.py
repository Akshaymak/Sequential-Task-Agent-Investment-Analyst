"""
backend/main.py
---------------
FastAPI application entry point.

All REST endpoints are defined here.  Business logic lives in
backend/pipeline.py and the agents/ layer.

Endpoints
---------
  POST  /analyze                – Trigger full sequential analysis pipeline
  GET   /report/{ticker}        – Latest analysis report for ticker
  GET   /dashboard/{ticker}     – Dashboard data (charts + summary)
  GET   /history/{ticker}       – Historical OHLCV price data
  GET   /news/{ticker}          – Latest news articles for ticker
  GET   /recommendation/{ticker}– Latest investment recommendation
  GET   /ratios/{ticker}        – Financial ratios
  GET   /comparison/{ticker}    – Competitor comparison table
  GET   /health                 – Liveness check
  GET   /docs                   – Swagger UI (built-in)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.database import get_db, init_db
from backend.pipeline import run_pipeline

settings = get_settings()

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_log_level,
        structlog.processors.JSONRenderer() if settings.log_format == "json"
        else structlog.dev.ConsoleRenderer(),
    ]
)
logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# App lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Import all ORM models so Base.metadata knows every table before create_all
    import backend.models.orm  # noqa: F401
    await init_db()
    logger.info("Database initialised")
    yield
    logger.info("Shutting down")


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Sequential Task Agent – AI-powered Investment Analyst using IBM Granite, "
        "Langflow, and Orchestrate."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------

class AnalyzeRequest(BaseModel):
    ticker: str = Field(..., description="Stock ticker symbol, e.g. AAPL", min_length=1, max_length=10)

    class Config:
        json_schema_extra = {"example": {"ticker": "AAPL"}}


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str


# ---------------------------------------------------------------------------
# In-memory result cache (replace with Redis in production)
# ---------------------------------------------------------------------------

_cache: dict[str, dict] = {}


def _get_cached(ticker: str) -> dict | None:
    return _cache.get(ticker.upper())


def _set_cached(ticker: str, data: dict) -> None:
    _cache[ticker.upper()] = data


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health() -> HealthResponse:
    """Liveness check."""
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        environment=settings.app_env,
    )


@app.post("/analyze", tags=["Analysis"])
async def analyze(
    request: AnalyzeRequest,
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    """
    Trigger the full 10-step sequential analysis pipeline for a ticker.

    This is the primary endpoint.  It runs all agents in order and caches
    the result.  Response time is typically 15-60 seconds depending on
    API rate limits.
    """
    ticker = request.ticker.upper().strip()
    logger.info("analyze endpoint called", ticker=ticker)

    try:
        result = await run_pipeline(ticker, db_session=db)
        # Remove raw price history from response (can be fetched via /history)
        response_data = {k: v for k, v in result.items() if k not in ("yfinance",)}
        _set_cached(ticker, result)  # cache under the user-typed ticker
        # Also cache under the resolved ticker (e.g. RELIANCE -> RELIANCE.NS)
        resolved = result.get("ticker", ticker)
        if resolved != ticker:
            _set_cached(resolved, result)
        return JSONResponse(content=response_data, status_code=status.HTTP_200_OK)
    except Exception as exc:
        logger.error("Pipeline failed", ticker=ticker, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis pipeline failed: {exc}",
        )


@app.get("/report/{ticker}", tags=["Reports"])
async def get_report(ticker: str, fmt: str = "html") -> Any:
    """
    Return the most recently generated report for ``ticker``.

    Query param ``fmt``: html (default) | json | pdf

    PDF behaviour
    -------------
    If wkhtmltopdf generated a real PDF file it is served directly.
    Otherwise the HTML report is served with a ``Content-Disposition``
    header that names it ``<ticker>_report.pdf`` and a small inline
    ``<script>`` that triggers the browser print dialog on load — the
    user can then "Save as PDF" from their browser's print panel.
    """
    import os
    from fastapi.responses import HTMLResponse

    ticker = ticker.upper()
    cached = _get_cached(ticker)
    if not cached:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No report found for {ticker}. Run POST /analyze first.",
        )
    report_meta = cached.get("report_meta", {})

    if fmt == "html":
        path = report_meta.get("html_path")
        if path and os.path.exists(path):
            return FileResponse(path, media_type="text/html")

    elif fmt == "pdf":
        # Prefer a real pre-generated PDF if available
        pdf_path = report_meta.get("pdf_path")
        if pdf_path and os.path.exists(pdf_path):
            return FileResponse(pdf_path, media_type="application/pdf")

        # Fallback: open the HTML report in-tab with a print-trigger script.
        # The browser renders it, window.print() fires, and the user chooses
        # "Save as PDF" from the print dialog.  No Content-Disposition header
        # so the browser opens the page instead of downloading a broken file.
        html_path = report_meta.get("html_path")
        if html_path and os.path.exists(html_path):
            html = open(html_path, encoding="utf-8").read()
            print_script = (
                "\n<script>window.addEventListener('load',function(){"
                "window.print();});</script>\n"
            )
            html = html.replace("</body>", print_script + "</body>")
            return HTMLResponse(content=html)

    elif fmt == "json":
        path = report_meta.get("json_path")
        if path and os.path.exists(path):
            return FileResponse(path, media_type="application/json")

    return JSONResponse(content=report_meta)


@app.get("/dashboard/{ticker}", tags=["Dashboard"])
async def get_dashboard(ticker: str) -> JSONResponse:
    """
    Return a pre-composed dashboard payload with all data needed by the
    React front-end (price, ratios, sentiment, risk, recommendation, etc.).
    """
    ticker = ticker.upper()
    cached = _get_cached(ticker)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis found for {ticker}.")

    info = cached.get("yfinance", {}).get("info", {})
    # yfinance field names vary by exchange — try several fallbacks
    current_price = (
        info.get("regularMarketPrice")
        or info.get("currentPrice")
        or info.get("ask")
        or info.get("previousClose")
    )
    return JSONResponse(
        content={
            "ticker": ticker,
            "company_name": info.get("shortName") or info.get("longName") or ticker,
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "current_price": current_price,
            "market_cap": info.get("marketCap"),
            "currency": info.get("currency", "USD"),
            "kpis": cached.get("kpis", {}),
            "ratios": cached.get("ratios", {}),
            "risk_assessment": cached.get("risk_assessment", {}),
            "sentiment_analysis": cached.get("sentiment_analysis", {}).get("aggregate", {}),
            "recommendation": cached.get("recommendation", {}),
            "predictions": {
                k: v for k, v in (cached.get("predictions") or {}).items()
                if k != "technical_analysis"
            },
            "report_meta": cached.get("report_meta", {}),
        }
    )


@app.get("/history/{ticker}", tags=["Market Data"])
async def get_history(ticker: str) -> JSONResponse:
    """Return the 1-year OHLCV price history for ``ticker``."""
    ticker = ticker.upper()
    cached = _get_cached(ticker)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No data for {ticker}.")
    history = cached.get("yfinance", {}).get("history", [])
    return JSONResponse(content={"ticker": ticker, "history": history})


@app.get("/news/{ticker}", tags=["News"])
async def get_news(ticker: str) -> JSONResponse:
    """Return the latest news articles and per-article sentiment for ``ticker``."""
    ticker = ticker.upper()
    cached = _get_cached(ticker)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No data for {ticker}.")
    return JSONResponse(
        content={
            "ticker": ticker,
            "news": cached.get("news", []),
            "sentiment": cached.get("sentiment_analysis", {}),
        }
    )


@app.get("/recommendation/{ticker}", tags=["Analysis"])
async def get_recommendation(ticker: str) -> JSONResponse:
    """Return the final investment recommendation for ``ticker``."""
    ticker = ticker.upper()
    cached = _get_cached(ticker)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No data for {ticker}.")
    return JSONResponse(content=cached.get("recommendation", {}))


@app.get("/ratios/{ticker}", tags=["Analysis"])
async def get_ratios(ticker: str) -> JSONResponse:
    """Return KPIs and all computed financial ratios for ``ticker``."""
    ticker = ticker.upper()
    cached = _get_cached(ticker)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No data for {ticker}.")
    return JSONResponse(
        content={
            "ticker": ticker,
            "kpis": cached.get("kpis", {}),
            "ratios": cached.get("ratios", {}),
        }
    )


@app.get("/comparison/{ticker}", tags=["Analysis"])
async def get_comparison(ticker: str) -> JSONResponse:
    """Return the competitor comparison table for ``ticker``."""
    ticker = ticker.upper()
    cached = _get_cached(ticker)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No data for {ticker}.")
    comp = cached.get("competitor_analysis", {})
    # Normalise: use ranked (sorted) list if comparison_table is empty/absent
    if not comp.get("comparison_table") and comp.get("ranked"):
        comp = {**comp, "comparison_table": comp["ranked"]}
    return JSONResponse(content=comp)


# ---------------------------------------------------------------------------
# Global exception handler
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal error occurred. Please check the logs."},
    )

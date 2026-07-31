"""
backend/pipeline.py
-------------------
Sequential Task Pipeline Orchestrator

Runs all 11 agents in strict dependency order:

  1  DataCollectorAgent
  2  DataValidationAgent
  3  FinancialRatioAgent        (KPI extraction + ratio calculation)
  4  CompetitorAgent            (async – fetches peer data in parallel)
  5  NewsAgent                  (async)
  6  SentimentAgent
  7  RiskAgent
  8  PredictionAgent
  9  RecommendationAgent
  10 ReportAgent

Each step is wrapped with:
  * Structured logging (step name, duration)
  * WorkflowLog persistence to the database
  * Tenacity retry for async steps that touch external APIs
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import datetime
from typing import Any

from agents.data_collector import DataCollectorAgent
from agents.validator import DataValidationAgent
from agents.ratio_agent import FinancialRatioAgent
from agents.competitor_agent import CompetitorAgent
from agents.news_agent import NewsAgent
from agents.sentiment_agent import SentimentAgent
from agents.risk_agent import RiskAgent
from agents.prediction_agent import PredictionAgent
from agents.recommendation_agent import RecommendationAgent
from agents.report_agent import ReportAgent

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Step wrapper with timing + optional DB logging
# ---------------------------------------------------------------------------

async def _run_step(
    step_name: str,
    step_order: int,
    run_id: str,
    coro_or_result,          # awaitable or sync result
    db_session=None,
) -> Any:
    """Execute one pipeline step, log timing, and persist to WorkflowLog."""
    from backend.models.orm import WorkflowLog, WorkflowStatusEnum

    logger.info("[%s] step=%s starting", run_id, step_name)
    t0 = time.monotonic()

    if db_session:
        log_entry = WorkflowLog(
            run_id=run_id,
            ticker="",
            step_name=step_name,
            step_order=step_order,
            status=WorkflowStatusEnum.RUNNING,
            started_at=datetime.utcnow(),
        )
        db_session.add(log_entry)
        await db_session.flush()

    try:
        if asyncio.iscoroutine(coro_or_result):
            result = await coro_or_result
        else:
            result = coro_or_result
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        if db_session:
            log_entry.status = WorkflowStatusEnum.COMPLETED
            log_entry.completed_at = datetime.utcnow()
            log_entry.duration_ms = elapsed_ms

        logger.info("[%s] step=%s completed in %dms", run_id, step_name, elapsed_ms)
        return result
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        if db_session:
            log_entry.status = WorkflowStatusEnum.FAILED
            log_entry.error_message = str(exc)
            log_entry.duration_ms = elapsed_ms
        logger.error("[%s] step=%s FAILED: %s", run_id, step_name, exc, exc_info=True)
        raise


# ---------------------------------------------------------------------------
# Main pipeline entry point
# ---------------------------------------------------------------------------

async def run_pipeline(ticker: str, db_session=None) -> dict[str, Any]:
    """
    Execute the complete 10-step sequential investment analysis pipeline.

    Parameters
    ----------
    ticker:
        Stock ticker symbol (e.g. "AAPL").
    db_session:
        Optional async SQLAlchemy session for workflow logging.

    Returns
    -------
    dict
        Full enriched payload containing all analysis results.
    """
    run_id = str(uuid.uuid4())[:12]
    logger.info("Pipeline starting for ticker=%s run_id=%s", ticker, run_id)

    # Instantiate agents (stateless — safe to re-use across calls)
    collector = DataCollectorAgent()
    validator = DataValidationAgent()
    ratio_agent = FinancialRatioAgent()
    competitor_agent = CompetitorAgent()
    news_agent = NewsAgent()
    sentiment_agent = SentimentAgent()
    risk_agent = RiskAgent()
    prediction_agent = PredictionAgent()
    rec_agent = RecommendationAgent()
    report_agent = ReportAgent()

    # ── Step 1: Data Collection ──────────────────────────────────────────────
    payload = await _run_step(
        "data_collection", 1, run_id,
        collector.run(ticker),
        db_session,
    )
    if db_session:
        payload["_run_id"] = run_id

    # ── Step 2: Validation ───────────────────────────────────────────────────
    payload = await _run_step(
        "validation", 2, run_id,
        asyncio.to_thread(validator.run, payload),
        db_session,
    )

    # ── Step 3 & 4: KPI Extraction + Ratio Calculation ───────────────────────
    payload = await _run_step(
        "ratio_calculation", 3, run_id,
        asyncio.to_thread(ratio_agent.run, payload),
        db_session,
    )

    # ── Step 5: Competitor Analysis (async – parallel peer fetching) ─────────
    payload = await _run_step(
        "competitor_analysis", 4, run_id,
        competitor_agent.run(payload),
        db_session,
    )

    # ── Step 6: News Collection (async) ──────────────────────────────────────
    payload = await _run_step(
        "news_collection", 5, run_id,
        news_agent.run(payload),
        db_session,
    )

    # ── Step 7: Sentiment Analysis ────────────────────────────────────────────
    payload = await _run_step(
        "sentiment_analysis", 6, run_id,
        asyncio.to_thread(sentiment_agent.run, payload),
        db_session,
    )

    # ── Step 8: Risk Assessment ───────────────────────────────────────────────
    payload = await _run_step(
        "risk_assessment", 7, run_id,
        asyncio.to_thread(risk_agent.run, payload),
        db_session,
    )

    # ── Step 9: Prediction ────────────────────────────────────────────────────
    payload = await _run_step(
        "prediction", 8, run_id,
        asyncio.to_thread(prediction_agent.run, payload),
        db_session,
    )

    # ── Step 10: Recommendation ───────────────────────────────────────────────
    payload = await _run_step(
        "recommendation", 9, run_id,
        asyncio.to_thread(rec_agent.run, payload),
        db_session,
    )

    # ── Step 11: Report Generation ────────────────────────────────────────────
    payload = await _run_step(
        "report_generation", 10, run_id,
        asyncio.to_thread(report_agent.run, payload),
        db_session,
    )

    logger.info("Pipeline completed for ticker=%s run_id=%s", ticker, run_id)
    return payload

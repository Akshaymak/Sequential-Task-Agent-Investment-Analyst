"""
agents/competitor_agent.py
--------------------------
Competitor Comparison Agent  –  Step 5

Responsibilities
----------------
* Map a target ticker to its known peer group (sector-based lookup + overrides).
* Collect KPIs and ratios for each peer using DataCollectorAgent + FinancialRatioAgent.
* Produce a comparison table ranked by revenue, market cap, PE, and margins.
* Append ``competitor_analysis`` to the pipeline payload.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from agents.data_collector import DataCollectorAgent
from agents.ratio_agent import FinancialRatioAgent
from agents.validator import DataValidationAgent

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Peer-group registry  (extend freely)
# ---------------------------------------------------------------------------

_PEER_MAP: dict[str, list[str]] = {
    # Technology – hardware / consumer electronics
    "AAPL": ["MSFT", "GOOGL", "AMZN", "META", "NVDA"],
    "MSFT": ["AAPL", "GOOGL", "AMZN", "META", "ORCL"],
    "GOOGL": ["MSFT", "META", "AMZN", "SNAP", "PINS"],
    "META":  ["GOOGL", "SNAP", "TWTR", "PINS", "TIKTOK"],
    # Semiconductors
    "NVDA": ["AMD", "INTC", "QCOM", "AVGO", "TSM"],
    "AMD":  ["NVDA", "INTC", "QCOM", "AVGO", "MCHP"],
    "INTC": ["NVDA", "AMD", "QCOM", "TSM", "AVGO"],
    # Electric vehicles / auto
    "TSLA": ["GM", "F", "RIVN", "NIO", "LCID"],
    # E-commerce / cloud
    "AMZN": ["MSFT", "GOOGL", "BABA", "JD", "SHOP"],
    # Finance
    "JPM":  ["BAC", "WFC", "GS", "MS", "C"],
    "BAC":  ["JPM", "WFC", "GS", "C", "USB"],
    # Healthcare
    "JNJ":  ["PFE", "MRK", "ABBV", "BMY", "LLY"],
    "PFE":  ["JNJ", "MRK", "ABBV", "BMY", "MRNA"],

    # ── Indian stocks (NSE) ──────────────────────────────────────────────────
    # Conglomerates / energy
    "RELIANCE.NS":  ["TCS.NS", "HDFCBANK.NS", "INFY.NS", "HINDUNILVR.NS"],
    "RELIANCE":     ["TCS.NS", "HDFCBANK.NS", "INFY.NS", "HINDUNILVR.NS"],
    # IT / Software
    "TCS.NS":       ["INFY.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS"],
    "TCS":          ["INFY.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS"],
    "INFY.NS":      ["TCS.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS"],
    "INFY":         ["TCS.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS"],
    "WIPRO.NS":     ["TCS.NS", "INFY.NS", "HCLTECH.NS", "TECHM.NS"],
    "WIPRO":        ["TCS.NS", "INFY.NS", "HCLTECH.NS", "TECHM.NS"],
    "HCLTECH.NS":   ["TCS.NS", "INFY.NS", "WIPRO.NS", "TECHM.NS"],
    "HCLTECH":      ["TCS.NS", "INFY.NS", "WIPRO.NS", "TECHM.NS"],
    # Banking / Finance
    "HDFCBANK.NS":  ["ICICIBANK.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
    "HDFCBANK":     ["ICICIBANK.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
    "ICICIBANK.NS": ["HDFCBANK.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
    "ICICIBANK":    ["HDFCBANK.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
    "SBIN.NS":      ["HDFCBANK.NS", "ICICIBANK.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
    "SBIN":         ["HDFCBANK.NS", "ICICIBANK.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
    # Automobiles
    "TATAMOTORS.NS": ["MARUTI.NS", "M&M.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS"],
    "TATAMOTORS":    ["MARUTI.NS", "M&M.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS"],
    "MARUTI.NS":     ["TATAMOTORS.NS", "M&M.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS"],
    "MARUTI":        ["TATAMOTORS.NS", "M&M.NS", "BAJAJ-AUTO.NS", "HEROMOTOCO.NS"],
    # Pharma
    "SUNPHARMA.NS":  ["CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS", "AUROPHARMA.NS"],
    "SUNPHARMA":     ["CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS", "AUROPHARMA.NS"],
    "CIPLA.NS":      ["SUNPHARMA.NS", "DRREDDY.NS", "DIVISLAB.NS", "AUROPHARMA.NS"],
    "CIPLA":         ["SUNPHARMA.NS", "DRREDDY.NS", "DIVISLAB.NS", "AUROPHARMA.NS"],
    # Consumer / FMCG
    "HINDUNILVR.NS": ["ITC.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS"],
    "HINDUNILVR":    ["ITC.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS"],
    "ITC.NS":        ["HINDUNILVR.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS"],
    "ITC":           ["HINDUNILVR.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS"],
}

_DEFAULT_PEER_COUNT = 4

_collector = DataCollectorAgent()
_validator = DataValidationAgent()
_ratio_agent = FinancialRatioAgent()


def _get_peers(ticker: str) -> list[str]:
    """Return peer tickers for ``ticker``; fall back to an empty list if unknown.

    Tries both the full ticker (e.g. RELIANCE.NS) and the base symbol without
    exchange suffix so callers need not worry about suffix normalisation.
    """
    upper = ticker.upper()
    peers = _PEER_MAP.get(upper)
    if peers is None:
        # Strip exchange suffix and try again (e.g. RELIANCE.NS -> RELIANCE)
        base = upper.split(".")[0]
        peers = _PEER_MAP.get(base, [])
    return peers[:_DEFAULT_PEER_COUNT]


def _summary_from_payload(payload: dict) -> dict[str, Any]:
    """Extract a lightweight comparison-row from a full pipeline payload."""
    info = payload.get("yfinance", {}).get("info", {})
    kpis = payload.get("kpis", {})
    ratios = payload.get("ratios", {})
    return {
        "ticker": payload.get("ticker"),
        "name": info.get("shortName", payload.get("ticker")),
        "sector": info.get("sector"),
        "market_cap": kpis.get("market_cap"),
        "revenue": kpis.get("revenue"),
        "net_income": kpis.get("net_income"),
        "ebitda": kpis.get("ebitda"),
        "eps": kpis.get("eps"),
        "pe_ratio": ratios.get("pe_ratio"),
        "pb_ratio": ratios.get("pb_ratio"),
        "gross_margin": ratios.get("gross_margin"),
        "operating_margin": ratios.get("operating_margin"),
        "net_margin": ratios.get("net_margin"),
        "revenue_growth_yoy": ratios.get("revenue_growth_yoy"),
        "roe": ratios.get("roe"),
        "debt_equity_ratio": ratios.get("debt_equity_ratio"),
        "dividend_yield": ratios.get("dividend_yield"),
        "current_price": info.get("regularMarketPrice"),
    }


async def _collect_peer_data(ticker: str) -> dict[str, Any]:
    """Run the mini pipeline (collect → validate → ratios) for one peer ticker."""
    try:
        raw = await _collector.run(ticker)
        validated = _validator.run(raw)
        enriched = _ratio_agent.run(validated)
        return _summary_from_payload(enriched)
    except Exception as exc:
        logger.warning("Failed to collect data for peer %s: %s", ticker, exc)
        return {"ticker": ticker, "error": str(exc)}


def _rank_peers(rows: list[dict]) -> list[dict]:
    """Sort peers by market cap descending, assign rank."""
    sorted_rows = sorted(
        rows,
        key=lambda r: (r.get("market_cap") or 0),
        reverse=True,
    )
    for i, row in enumerate(sorted_rows, 1):
        row["rank"] = i
    return sorted_rows


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class CompetitorAgent:
    """
    Sequential Task Agent – Step 5: Competitor Comparison.

    Fetches KPIs for peer companies and produces a ranked comparison table.
    """

    async def run(self, payload: dict) -> dict:
        """
        Enrich ``payload`` with a ``competitor_analysis`` key.

        Parameters
        ----------
        payload:
            Output from FinancialRatioAgent (must contain ``kpis`` and ``ratios``).

        Returns
        -------
        dict
            Input payload enriched with ``competitor_analysis``.
        """
        ticker = payload.get("ticker", "UNKNOWN")
        logger.info("CompetitorAgent starting for ticker=%s", ticker)

        peers = _get_peers(ticker)
        if not peers:
            logger.info("No peers registered for ticker=%s, skipping comparison", ticker)
            return {**payload, "competitor_analysis": {"peers": [], "comparison_table": [], "ranked": []}}

        # Fetch all peers concurrently
        peer_summaries = await asyncio.gather(
            *[_collect_peer_data(p) for p in peers],
            return_exceptions=False,
        )

        # Include the target itself in the table
        target_summary = _summary_from_payload(payload)
        all_rows = [target_summary, *peer_summaries]
        ranked = _rank_peers(all_rows)

        competitor_analysis = {
            "target": ticker,
            "peers": peers,
            "comparison_table": all_rows,
            "ranked": ranked,
            "best_value_pe": min(
                (r for r in ranked if r.get("pe_ratio") and r.get("pe_ratio") > 0),
                key=lambda r: r["pe_ratio"],
                default=None,
            ),
            "highest_margin": max(
                (r for r in ranked if r.get("net_margin") is not None),
                key=lambda r: r.get("net_margin") or 0,
                default=None,
            ),
            "fastest_growth": max(
                (r for r in ranked if r.get("revenue_growth_yoy") is not None),
                key=lambda r: r.get("revenue_growth_yoy") or 0,
                default=None,
            ),
        }

        logger.info("CompetitorAgent completed for ticker=%s – peers=%d", ticker, len(peers))
        return {**payload, "competitor_analysis": competitor_analysis}

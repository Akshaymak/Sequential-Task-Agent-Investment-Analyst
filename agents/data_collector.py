"""
agents/data_collector.py
------------------------
Data Collection Agent

Responsibilities
----------------
* Collect current stock price, OHLCV history, and metadata via yfinance.
* Collect income statement, balance sheet, and cash flow data.
* Fetch analyst ratings via Finnhub.
* Retrieve latest SEC EDGAR filings.
* Return a single, standardized CollectedData payload.

All network calls use ``tenacity`` for automatic retries with exponential back-off.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Optional

import httpx
import yfinance as yf
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_RETRY = dict(
    retry=retry_if_exception_type((httpx.HTTPError, Exception)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True,
)


# ---------------------------------------------------------------------------
# Schema helpers
# ---------------------------------------------------------------------------

def _clean_dict(d: dict) -> dict:
    """Recursively convert non-serialisable types to safe primitives.

    Keys are always stringified (handles pandas Timestamp keys).
    Values are converted: numpy scalars → float/int, Timestamps → ISO str,
    NaN/inf → None, nested dicts → recursed.
    """
    import math
    out: dict = {}
    for k, v in d.items():
        str_k = k.isoformat() if hasattr(k, "isoformat") else str(k)
        if isinstance(v, dict):
            out[str_k] = _clean_dict(v)
        elif hasattr(v, "item"):          # numpy scalar (int/float)
            raw = v.item()
            out[str_k] = None if isinstance(raw, float) and not math.isfinite(raw) else raw
        elif hasattr(v, "isoformat"):     # datetime / Timestamp
            out[str_k] = v.isoformat()
        elif isinstance(v, float) and not math.isfinite(v):
            out[str_k] = None            # NaN / inf → null
        elif v is None or isinstance(v, (str, int, float, bool, list)):
            out[str_k] = v
        else:
            out[str_k] = str(v)
    return out


def _serialise_history(history: list[dict]) -> list[dict]:
    """Convert raw yfinance history records to JSON-safe dicts.

    The 'Date' column comes back as a pandas Timestamp; convert it to a
    plain ISO date string so it can be serialised and parsed by Plotly.
    """
    out = []
    for rec in history:
        row: dict = {}
        for k, v in rec.items():
            if hasattr(v, "isoformat"):          # Timestamp → "2024-01-15"
                row[str(k)] = v.date().isoformat() if hasattr(v, "date") else v.isoformat()
            elif hasattr(v, "item"):             # numpy scalar
                row[str(k)] = v.item()
            elif isinstance(v, float):
                import math
                row[str(k)] = None if not math.isfinite(v) else v
            else:
                row[str(k)] = v
        out.append(row)
    return out


# ---------------------------------------------------------------------------
# Yahoo Finance helpers (sync, run in thread)
# ---------------------------------------------------------------------------

# Known Indian exchange suffixes supported by yfinance
_INDIAN_SUFFIXES = [".NS", ".BO"]


def _yf_fetch(ticker: str) -> dict[str, Any]:
    """Blocking yfinance fetch – executed in a thread pool.

    For Indian stocks yfinance requires the exchange suffix (e.g. RELIANCE.NS).
    If the bare ticker returns no price data we automatically retry with .NS
    (NSE) and then .BO (BSE) suffixes.
    """
    resolved_ticker = ticker

    def _try_ticker(sym: str) -> tuple[dict, list[dict], dict, dict, dict]:
        t = yf.Ticker(sym)
        info = t.info or {}

        hist_raw = t.history(period="1y", interval="1d")
        history: list[dict] = []
        if not hist_raw.empty:
            hist_raw.reset_index(inplace=True)
            # Convert raw records → JSON-safe dicts (Timestamps, numpy types, NaN)
            history = _serialise_history(hist_raw.to_dict(orient="records"))

        # .T transposes so the DataFrame index (row names) become top-level keys,
        # matching the {row_name: {date_str: value}} shape that ratio_agent expects.
        income_raw = t.financials
        income: dict = {}
        if income_raw is not None and not income_raw.empty:
            income = _clean_dict(income_raw.T.to_dict())

        balance_raw = t.balance_sheet
        balance: dict = {}
        if balance_raw is not None and not balance_raw.empty:
            balance = _clean_dict(balance_raw.T.to_dict())

        cashflow_raw = t.cashflow
        cashflow: dict = {}
        if cashflow_raw is not None and not cashflow_raw.empty:
            cashflow = _clean_dict(cashflow_raw.T.to_dict())

        return info, history, income, balance, cashflow

    info, history, income, balance, cashflow = _try_ticker(ticker)

    # If no price data and ticker has no exchange suffix, try Indian exchange suffixes
    has_no_price = not history and not info.get("regularMarketPrice") and not info.get("currentPrice")
    has_no_suffix = "." not in ticker
    if has_no_price and has_no_suffix:
        for suffix in _INDIAN_SUFFIXES:
            candidate = ticker + suffix
            logger.info("No data for %s, retrying as %s", ticker, candidate)
            c_info, c_hist, c_income, c_balance, c_cashflow = _try_ticker(candidate)
            if c_hist or c_info.get("regularMarketPrice") or c_info.get("currentPrice"):
                resolved_ticker = candidate
                info, history, income, balance, cashflow = c_info, c_hist, c_income, c_balance, c_cashflow
                logger.info("Resolved %s -> %s", ticker, candidate)
                break

    return {
        "resolved_ticker": resolved_ticker,
        "info": _clean_dict(info),
        "history": history,
        "income_statement": income,
        "balance_sheet": balance,
        "cash_flow": cashflow,
    }


# ---------------------------------------------------------------------------
# Finnhub helpers
# ---------------------------------------------------------------------------

@retry(**_RETRY)
async def _fetch_finnhub_ratings(ticker: str, client: httpx.AsyncClient) -> list[dict]:
    """Fetch analyst consensus ratings from Finnhub."""
    if not settings.finnhub_api_key:
        return []
    url = f"{settings.finnhub_base_url}/stock/recommendation"
    resp = await client.get(
        url,
        params={"symbol": ticker, "token": settings.finnhub_api_key},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


@retry(**_RETRY)
async def _fetch_finnhub_earnings(ticker: str, client: httpx.AsyncClient) -> list[dict]:
    """Fetch recent earnings surprises from Finnhub."""
    if not settings.finnhub_api_key:
        return []
    url = f"{settings.finnhub_base_url}/stock/earnings"
    resp = await client.get(
        url,
        params={"symbol": ticker, "token": settings.finnhub_api_key},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# SEC EDGAR helpers
# ---------------------------------------------------------------------------

@retry(**_RETRY)
async def _fetch_sec_filings(ticker: str, client: httpx.AsyncClient) -> list[dict]:
    """
    Retrieve recent SEC filings for the company identified by ``ticker``.
    Uses the EDGAR full-text search / submissions API (no API key required).
    """
    headers = {"User-Agent": settings.sec_edgar_user_agent}
    # Step 1: resolve CIK from ticker
    cik_url = f"{settings.sec_edgar_base_url}/submissions/CIK{ticker}.json"
    try:
        resp = await client.get(cik_url, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        filings = data.get("filings", {}).get("recent", {})
        forms = filings.get("form", [])
        dates = filings.get("filingDate", [])
        accession = filings.get("accessionNumber", [])
        result = [
            {"form": f, "date": d, "accession": a}
            for f, d, a in zip(forms[:20], dates[:20], accession[:20])
        ]
        return result
    except Exception as exc:
        logger.warning("SEC EDGAR lookup failed for %s: %s", ticker, exc)
        return []


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class DataCollectorAgent:
    """
    Sequential Task Agent – Step 1: Data Collection.

    Returns a standardised JSON-serialisable dictionary containing
    all raw financial data for downstream agents.
    """

    async def run(self, ticker: str) -> dict[str, Any]:
        """
        Collect all available data for ``ticker`` and return a
        consolidated payload.

        Parameters
        ----------
        ticker:
            Stock ticker symbol (e.g. "AAPL", "MSFT").

        Returns
        -------
        dict
            Keys: ticker, timestamp, yfinance, ratings, earnings, sec_filings
        """
        logger.info("DataCollectorAgent starting for ticker=%s", ticker)
        ticker = ticker.upper().strip()

        # Run blocking yfinance call in thread pool
        loop = asyncio.get_event_loop()
        yf_data = await loop.run_in_executor(None, _yf_fetch, ticker)

        async with httpx.AsyncClient() as client:
            ratings, earnings, sec_filings = await asyncio.gather(
                _fetch_finnhub_ratings(ticker, client),
                _fetch_finnhub_earnings(ticker, client),
                _fetch_sec_filings(ticker, client),
                return_exceptions=True,
            )

        # Replace exception stubs with empty lists so the pipeline continues
        if isinstance(ratings, Exception):
            logger.warning("Ratings fetch failed: %s", ratings)
            ratings = []
        if isinstance(earnings, Exception):
            logger.warning("Earnings fetch failed: %s", earnings)
            earnings = []
        if isinstance(sec_filings, Exception):
            logger.warning("SEC filings fetch failed: %s", sec_filings)
            sec_filings = []

        # Use the resolved ticker (may have .NS/.BO suffix appended for Indian stocks)
        resolved = yf_data.pop("resolved_ticker", ticker)

        payload = {
            "ticker": resolved,
            "original_ticker": ticker,
            "timestamp": datetime.utcnow().isoformat(),
            "yfinance": yf_data,
            "analyst_ratings": ratings,
            "earnings_history": earnings,
            "sec_filings": sec_filings,
        }

        logger.info("DataCollectorAgent completed for ticker=%s", ticker)
        return payload

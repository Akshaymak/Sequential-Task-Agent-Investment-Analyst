"""
agents/ratio_agent.py
---------------------
Financial Ratio Agent  –  Steps 3 & 4

Responsibilities
----------------
Step 3  –  KPI Extraction
    Extract Revenue, Net Income, Gross Margin, Operating Margin, Debt,
    Cash, Free Cash Flow, EBITDA, EPS, ROE, ROA, Book Value, PE, PEG, PB.

Step 4  –  Ratio Calculation
    Current Ratio, Quick Ratio, Debt/Equity, Profit Margin,
    Operating Margin, Net Margin, ROE, ROA, EPS Growth (YoY),
    Revenue Growth (YoY), Free Cash Flow Margin, Interest Coverage,
    Dividend Yield.

All results are stored back into the pipeline payload as ``kpis`` and
``ratios`` keys.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    """Return numerator / denominator, or None if either is missing/zero."""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def _pct(value: Optional[float]) -> Optional[float]:
    """Convert a ratio to a percentage rounded to 4 dp, or None."""
    return round(value * 100, 4) if value is not None else None


def _latest_value(statement: dict, key: str) -> Optional[float]:
    """
    yfinance returns statements as {row_key: {date_str: value, ...}}.
    Return the value for the most recent period, or None.
    """
    row = statement.get(key, {})
    if not row:
        return None
    # Dates are ISO strings; take the most recent
    try:
        latest_date = sorted(row.keys())[-1]
        v = row[latest_date]
        return float(v) if v is not None else None
    except (ValueError, IndexError, TypeError):
        return None


def _prev_value(statement: dict, key: str) -> Optional[float]:
    """Return the second-most-recent period value, or None."""
    row = statement.get(key, {})
    if not row:
        return None
    try:
        dates = sorted(row.keys())
        if len(dates) < 2:
            return None
        v = row[dates[-2]]
        return float(v) if v is not None else None
    except (ValueError, IndexError, TypeError):
        return None


# ---------------------------------------------------------------------------
# KPI Extraction
# ---------------------------------------------------------------------------

def extract_kpis(info: dict, income: dict, balance: dict, cashflow: dict) -> dict[str, Any]:
    """
    Extract the most important Key Performance Indicators from raw data.

    Returns
    -------
    dict
        Flat key→value mapping of KPIs.
    """
    revenue = _latest_value(income, "Total Revenue")
    net_income = _latest_value(income, "Net Income")
    gross_profit = _latest_value(income, "Gross Profit")
    operating_income = _latest_value(income, "Operating Income")
    ebitda = _latest_value(income, "EBITDA") or info.get("ebitda")
    interest_expense = _latest_value(income, "Interest Expense")

    total_assets = _latest_value(balance, "Total Assets")
    total_liabilities = _latest_value(balance, "Total Liabilities Net Minority Interest")
    total_equity = _latest_value(balance, "Total Equity Gross Minority Interest")
    current_assets = _latest_value(balance, "Current Assets")
    current_liabilities = _latest_value(balance, "Current Liabilities")
    total_debt = _latest_value(balance, "Total Debt") or info.get("totalDebt")
    cash = _latest_value(balance, "Cash And Cash Equivalents") or info.get("totalCash")
    inventory = _latest_value(balance, "Inventory")
    book_value_per_share = info.get("bookValue")

    free_cash_flow = _latest_value(cashflow, "Free Cash Flow") or info.get("freeCashflow")
    operating_cash_flow = _latest_value(cashflow, "Operating Cash Flow")

    eps = info.get("trailingEps")
    pe = info.get("trailingPE") or info.get("forwardPE")
    peg = info.get("pegRatio")
    pb = info.get("priceToBook")
    dividend_yield = info.get("dividendYield")
    market_cap = info.get("marketCap")
    shares_outstanding = info.get("sharesOutstanding")

    return {
        # Income statement
        "revenue": revenue,
        "net_income": net_income,
        "gross_profit": gross_profit,
        "operating_income": operating_income,
        "ebitda": ebitda,
        "interest_expense": interest_expense,
        # Balance sheet
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity": total_equity,
        "current_assets": current_assets,
        "current_liabilities": current_liabilities,
        "total_debt": total_debt,
        "cash": cash,
        "inventory": inventory,
        "book_value_per_share": book_value_per_share,
        # Cash flow
        "free_cash_flow": free_cash_flow,
        "operating_cash_flow": operating_cash_flow,
        # Market data
        "eps": eps,
        "pe_ratio": pe,
        "peg_ratio": peg,
        "pb_ratio": pb,
        "dividend_yield": dividend_yield,
        "market_cap": market_cap,
        "shares_outstanding": shares_outstanding,
    }


# ---------------------------------------------------------------------------
# Ratio Calculation
# ---------------------------------------------------------------------------

def calculate_ratios(
    kpis: dict[str, Any],
    info: dict,
    income: dict,
    cashflow: dict,
) -> dict[str, Any]:
    """
    Calculate all financial ratios from KPIs.

    Returns
    -------
    dict
        Flat key→value mapping of calculated ratios.
    """
    revenue = kpis.get("revenue")
    net_income = kpis.get("net_income")
    gross_profit = kpis.get("gross_profit")
    operating_income = kpis.get("operating_income")
    ebitda = kpis.get("ebitda")
    interest_expense = kpis.get("interest_expense")
    total_equity = kpis.get("total_equity")
    total_assets = kpis.get("total_assets")
    total_debt = kpis.get("total_debt")
    current_assets = kpis.get("current_assets")
    current_liabilities = kpis.get("current_liabilities")
    inventory = kpis.get("inventory")
    free_cash_flow = kpis.get("free_cash_flow")
    dividend_yield = kpis.get("dividend_yield")

    # YoY growth helpers
    prev_revenue = _prev_value(income, "Total Revenue")
    prev_eps_value = _latest_value(income, "Diluted EPS")
    prev_eps = _prev_value(income, "Diluted EPS")

    # ── Liquidity ─────────────────────────────────────────────────────────────
    current_ratio = _safe_div(current_assets, current_liabilities)
    quick_assets = (current_assets or 0) - (inventory or 0)
    quick_ratio = _safe_div(quick_assets, current_liabilities)

    # ── Leverage ──────────────────────────────────────────────────────────────
    debt_equity_ratio = _safe_div(total_debt, total_equity)
    interest_coverage = _safe_div(ebitda, abs(interest_expense) if interest_expense else None)

    # ── Profitability ─────────────────────────────────────────────────────────
    gross_margin = _pct(_safe_div(gross_profit, revenue))
    operating_margin = _pct(_safe_div(operating_income, revenue))
    net_margin = _pct(_safe_div(net_income, revenue))
    roe = _pct(_safe_div(net_income, total_equity))
    roa = _pct(_safe_div(net_income, total_assets))
    free_cash_flow_margin = _pct(_safe_div(free_cash_flow, revenue))

    # ── Growth ────────────────────────────────────────────────────────────────
    revenue_growth_yoy = _pct(_safe_div((revenue or 0) - (prev_revenue or 0), prev_revenue))
    eps_growth_yoy = _pct(
        _safe_div(
            (prev_eps_value or 0) - (prev_eps or 0),
            abs(prev_eps) if prev_eps else None,
        )
    )

    # ── Valuation (pulled from info dict) ────────────────────────────────────
    pe_ratio = kpis.get("pe_ratio")
    pb_ratio = kpis.get("pb_ratio")
    peg_ratio = kpis.get("peg_ratio")
    ps_ratio = _safe_div(kpis.get("market_cap"), revenue)
    ev = (kpis.get("market_cap") or 0) + (total_debt or 0) - (kpis.get("cash") or 0)
    ev_ebitda = _safe_div(ev, ebitda)

    # ── Dividend ──────────────────────────────────────────────────────────────
    payout_ratio = info.get("payoutRatio")

    return {
        # Liquidity
        "current_ratio": round(current_ratio, 4) if current_ratio is not None else None,
        "quick_ratio": round(quick_ratio, 4) if quick_ratio is not None else None,
        # Leverage
        "debt_equity_ratio": round(debt_equity_ratio, 4) if debt_equity_ratio is not None else None,
        "interest_coverage": round(interest_coverage, 4) if interest_coverage is not None else None,
        # Profitability (%)
        "gross_margin": gross_margin,
        "operating_margin": operating_margin,
        "net_margin": net_margin,
        "roe": roe,
        "roa": roa,
        "free_cash_flow_margin": free_cash_flow_margin,
        # Growth (%)
        "revenue_growth_yoy": revenue_growth_yoy,
        "eps_growth_yoy": eps_growth_yoy,
        # Valuation
        "pe_ratio": pe_ratio,
        "pb_ratio": pb_ratio,
        "peg_ratio": peg_ratio,
        "ps_ratio": round(ps_ratio, 4) if ps_ratio is not None else None,
        "ev_ebitda": round(ev_ebitda, 4) if ev_ebitda is not None else None,
        # Dividend
        "dividend_yield": round((dividend_yield or 0) * 100, 4) if dividend_yield else None,
        "payout_ratio": round((payout_ratio or 0) * 100, 4) if payout_ratio else None,
    }


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class FinancialRatioAgent:
    """
    Sequential Task Agent – Steps 3 & 4: KPI Extraction + Ratio Calculation.

    Consumes the validated pipeline payload and appends ``kpis`` and
    ``ratios`` keys to it.
    """

    def run(self, validated: dict) -> dict:
        """
        Extract KPIs and calculate ratios.

        Parameters
        ----------
        validated:
            Payload from DataValidationAgent.

        Returns
        -------
        dict
            Input payload enriched with ``kpis`` and ``ratios``.
        """
        ticker = validated.get("ticker", "UNKNOWN")
        logger.info("FinancialRatioAgent starting for ticker=%s", ticker)

        yf = validated.get("yfinance", {})
        info = yf.get("info", {})
        income = yf.get("income_statement", {})
        balance = yf.get("balance_sheet", {})
        cashflow = yf.get("cash_flow", {})

        kpis = extract_kpis(info, income, balance, cashflow)
        ratios = calculate_ratios(kpis, info, income, cashflow)

        logger.info("FinancialRatioAgent completed for ticker=%s", ticker)
        return {**validated, "kpis": kpis, "ratios": ratios}

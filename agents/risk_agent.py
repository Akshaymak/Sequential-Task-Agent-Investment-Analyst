"""
agents/risk_agent.py
---------------------
Risk Assessment Agent  –  Step 8

Responsibilities
----------------
Evaluate and score 8 risk dimensions:

  1. Liquidity risk    – current & quick ratio analysis
  2. Market risk       – beta, volatility (52-week high/low range)
  3. Sector risk       – sector-level macro risk table
  4. Valuation risk    – PE / PB vs sector median
  5. Debt risk         – debt/equity, interest coverage
  6. News/sentiment risk – from SentimentAgent output
  7. Macroeconomic risk  – fixed macro backdrop risk (updated by analyst)
  8. Earnings risk       – EPS growth trend, earnings surprise history

Each dimension is scored 0–100 (lower = safer).
An Overall Risk Score (0–100) is computed as a weighted average.
A Risk Level label (Low / Medium / High / Very High) is assigned.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sector-level macro risk baseline (1–100; higher = riskier)
# ---------------------------------------------------------------------------

_SECTOR_RISK: dict[str, float] = {
    "Technology": 55,
    "Consumer Cyclical": 65,
    "Healthcare": 40,
    "Financials": 60,
    "Financial Services": 60,
    "Communication Services": 55,
    "Industrials": 50,
    "Energy": 70,
    "Basic Materials": 65,
    "Consumer Defensive": 30,
    "Utilities": 25,
    "Real Estate": 45,
}

# Dimension weights  (must sum to 1.0)
_WEIGHTS = {
    "liquidity": 0.12,
    "market": 0.15,
    "sector": 0.08,
    "valuation": 0.12,
    "debt": 0.18,
    "news_sentiment": 0.15,
    "macroeconomic": 0.10,
    "earnings": 0.10,
}

assert abs(sum(_WEIGHTS.values()) - 1.0) < 1e-6, "Risk weights must sum to 1.0"


# ---------------------------------------------------------------------------
# Dimension scorers
# ---------------------------------------------------------------------------

def _score_liquidity(ratios: dict) -> tuple[float, str]:
    cr = ratios.get("current_ratio") or 0
    qr = ratios.get("quick_ratio") or 0
    score = 50.0
    if cr >= 2.0 and qr >= 1.0:
        score = 15.0
    elif cr >= 1.5 and qr >= 0.8:
        score = 30.0
    elif cr >= 1.0 and qr >= 0.5:
        score = 50.0
    elif cr >= 0.7:
        score = 70.0
    else:
        score = 90.0
    note = f"Current ratio={cr:.2f}, Quick ratio={qr:.2f}"
    return score, note


def _score_market(info: dict) -> tuple[float, str]:
    beta = info.get("beta") or 1.0
    high52 = info.get("fiftyTwoWeekHigh") or 0
    low52 = info.get("fiftyTwoWeekLow") or 0
    price = info.get("regularMarketPrice") or 0

    beta_score = min(100, max(0, (beta - 0.5) / 1.5 * 80))

    vol_range_pct = ((high52 - low52) / low52 * 100) if low52 > 0 else 50
    vol_score = min(100, vol_range_pct * 0.8)

    score = (beta_score * 0.5 + vol_score * 0.5)
    note = f"Beta={beta:.2f}, 52-week range {vol_range_pct:.1f}%"
    return round(score, 2), note


def _score_sector(sector: str) -> tuple[float, str]:
    score = _SECTOR_RISK.get(sector, 55.0)
    return score, f"Sector={sector}"


def _score_valuation(ratios: dict, info: dict) -> tuple[float, str]:
    pe = ratios.get("pe_ratio") or info.get("trailingPE") or 0
    pb = ratios.get("pb_ratio") or info.get("priceToBook") or 0
    score = 50.0
    notes = []
    if pe > 0:
        if pe < 15:
            score -= 15
            notes.append(f"PE={pe:.1f} (cheap)")
        elif pe < 25:
            score += 0
            notes.append(f"PE={pe:.1f} (fair)")
        elif pe < 40:
            score += 15
            notes.append(f"PE={pe:.1f} (elevated)")
        else:
            score += 30
            notes.append(f"PE={pe:.1f} (high)")
    if pb > 0:
        if pb > 10:
            score += 15
            notes.append(f"PB={pb:.1f} (very high)")
        elif pb > 5:
            score += 8
    score = max(0, min(100, score))
    return round(score, 2), "; ".join(notes) or "No valuation data"


def _score_debt(ratios: dict) -> tuple[float, str]:
    de = ratios.get("debt_equity_ratio") or 0
    ic = ratios.get("interest_coverage") or 0
    score = 50.0
    if de > 3.0:
        score = 85.0
    elif de > 2.0:
        score = 70.0
    elif de > 1.0:
        score = 55.0
    elif de > 0.5:
        score = 35.0
    else:
        score = 20.0
    if ic > 0 and ic < 2.0:
        score = min(100, score + 20)
    note = f"D/E={de:.2f}, Interest coverage={ic:.1f}"
    return round(score, 2), note


def _score_news_sentiment(sentiment_analysis: dict) -> tuple[float, str]:
    agg = sentiment_analysis.get("aggregate", {})
    base_risk = agg.get("average_risk_score", 50.0)
    events = agg.get("key_events", [])
    bump = 10 * sum(1 for e in events if e in ("legal_risk", "regulatory_scrutiny", "workforce_reduction"))
    score = min(100, base_risk + bump)
    note = f"Sentiment={agg.get('overall_sentiment','neutral')}, events={events}"
    return round(score, 2), note


def _score_macro() -> tuple[float, str]:
    # Placeholder: a real system would pull yield curve, inflation, PMI live
    return 55.0, "Macro risk based on static baseline (update with live feed)"


def _score_earnings(kpis: dict, payload: dict) -> tuple[float, str]:
    eps_growth = kpis.get("eps_growth_yoy") or 0
    earnings_history = payload.get("earnings_history", [])

    miss_count = sum(
        1 for e in earnings_history
        if isinstance(e, dict) and (e.get("actual", 0) or 0) < (e.get("estimate", 0) or 0)
    )
    score = 50.0
    if eps_growth > 20:
        score -= 15
    elif eps_growth < -10:
        score += 20
    score += min(30, miss_count * 10)
    score = max(0, min(100, score))
    note = f"EPS growth YoY={eps_growth:.1f}%, earnings misses last 4Q={miss_count}"
    return round(score, 2), note


# ---------------------------------------------------------------------------
# Risk label
# ---------------------------------------------------------------------------

def _risk_label(score: float) -> str:
    if score < 25:
        return "Low"
    if score < 50:
        return "Medium"
    if score < 75:
        return "High"
    return "Very High"


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class RiskAgent:
    """
    Sequential Task Agent – Step 8: Risk Assessment.

    Produces an Overall Risk Score (0–100) and dimension-level breakdown.
    """

    def run(self, payload: dict) -> dict:
        """
        Evaluate risk for the company in ``payload``.

        Parameters
        ----------
        payload:
            Output from SentimentAgent (must contain ``kpis``, ``ratios``,
            ``sentiment_analysis``).

        Returns
        -------
        dict
            Payload enriched with ``risk_assessment``.
        """
        ticker = payload.get("ticker", "UNKNOWN")
        logger.info("RiskAgent starting for ticker=%s", ticker)

        info = payload.get("yfinance", {}).get("info", {})
        kpis = payload.get("kpis", {})
        ratios = payload.get("ratios", {})
        sentiment = payload.get("sentiment_analysis", {})
        sector = info.get("sector", "Unknown")

        dimensions: dict[str, Any] = {}

        liq_score, liq_note = _score_liquidity(ratios)
        dimensions["liquidity"] = {"score": liq_score, "note": liq_note}

        mkt_score, mkt_note = _score_market(info)
        dimensions["market"] = {"score": mkt_score, "note": mkt_note}

        sec_score, sec_note = _score_sector(sector)
        dimensions["sector"] = {"score": sec_score, "note": sec_note}

        val_score, val_note = _score_valuation(ratios, info)
        dimensions["valuation"] = {"score": val_score, "note": val_note}

        debt_score, debt_note = _score_debt(ratios)
        dimensions["debt"] = {"score": debt_score, "note": debt_note}

        news_score, news_note = _score_news_sentiment(sentiment)
        dimensions["news_sentiment"] = {"score": news_score, "note": news_note}

        macro_score, macro_note = _score_macro()
        dimensions["macroeconomic"] = {"score": macro_score, "note": macro_note}

        earn_score, earn_note = _score_earnings(kpis, payload)
        dimensions["earnings"] = {"score": earn_score, "note": earn_note}

        # Weighted overall risk
        overall = sum(_WEIGHTS[dim] * dimensions[dim]["score"] for dim in _WEIGHTS)
        overall = round(overall, 2)

        risk_assessment = {
            "overall_risk_score": overall,
            "risk_level": _risk_label(overall),
            "dimensions": dimensions,
            "weights": _WEIGHTS,
        }

        logger.info(
            "RiskAgent completed for ticker=%s – score=%.1f (%s)",
            ticker,
            overall,
            _risk_label(overall),
        )
        return {**payload, "risk_assessment": risk_assessment}

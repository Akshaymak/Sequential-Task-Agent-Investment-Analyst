"""
agents/recommendation_agent.py
--------------------------------
Recommendation Agent  –  Step 10

Responsibilities
----------------
* Synthesise all upstream signals into a final investment recommendation.
* Categories: Strong Buy / Buy / Accumulate / Hold / Reduce / Sell / Strong Sell.
* Include reasoning, confidence score (0–1), supporting evidence, risk level,
  and suggested investment horizon.
* Use IBM Granite for an explainable natural-language justification.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Recommendation tiers
_TIERS = ["Strong Buy", "Buy", "Accumulate", "Hold", "Reduce", "Sell", "Strong Sell"]

# ---------------------------------------------------------------------------
# Composite score → recommendation mapping
# Higher score = more bullish
# ---------------------------------------------------------------------------

def _map_score_to_recommendation(score: float) -> str:
    if score >= 80:
        return "Strong Buy"
    if score >= 65:
        return "Buy"
    if score >= 52:
        return "Accumulate"
    if score >= 40:
        return "Hold"
    if score >= 28:
        return "Reduce"
    if score >= 15:
        return "Sell"
    return "Strong Sell"


# ---------------------------------------------------------------------------
# Component scoring
# ---------------------------------------------------------------------------

def _valuation_score(ratios: dict, info: dict) -> float:
    """0–25: higher is cheaper/better valued."""
    pe = ratios.get("pe_ratio") or info.get("trailingPE") or 0
    peg = ratios.get("peg_ratio") or 0
    pb = ratios.get("pb_ratio") or 0
    score = 12.5  # start neutral
    if 0 < pe < 15:
        score += 8
    elif 15 <= pe < 25:
        score += 4
    elif pe > 40:
        score -= 6
    if 0 < peg < 1:
        score += 5
    elif peg > 2:
        score -= 4
    if 0 < pb < 2:
        score += 3
    return max(0, min(25, score))


def _fundamental_score(ratios: dict, kpis: dict) -> float:
    """0–25: higher = stronger fundamentals."""
    score = 12.5
    nm = ratios.get("net_margin") or 0
    roe = ratios.get("roe") or 0
    rev_growth = ratios.get("revenue_growth_yoy") or 0
    fcf_margin = ratios.get("free_cash_flow_margin") or 0
    de = ratios.get("debt_equity_ratio") or 0

    score += min(5, nm / 4)            # 20% net margin → +5
    score += min(5, roe / 8)           # 40% ROE → +5
    score += min(4, rev_growth / 5)    # 20% revenue growth → +4
    score += min(3, fcf_margin / 10)   # 30% FCF margin → +3
    if de < 0.5:
        score += 4
    elif de > 2.5:
        score -= 4
    return max(0, min(25, score))


def _sentiment_score(sentiment_analysis: dict) -> float:
    """0–25: higher = more positive sentiment."""
    agg = sentiment_analysis.get("aggregate", {})
    overall = agg.get("overall_sentiment", "neutral")
    conf = agg.get("average_confidence", 0.5)
    risk = agg.get("average_risk_score", 50)

    base = {"positive": 20, "neutral": 12.5, "negative": 5}.get(overall, 12.5)
    adj = base + (conf - 0.5) * 5 - (risk - 50) * 0.1
    return max(0, min(25, adj))


def _risk_score_inv(risk_assessment: dict) -> float:
    """0–25: higher = lower risk (inverse of risk score)."""
    overall_risk = risk_assessment.get("overall_risk_score", 50)
    return max(0, min(25, 25 - overall_risk * 0.25))


def _compute_composite(payload: dict) -> tuple[float, dict]:
    """Compute a composite [0–100] bullishness score."""
    ratios = payload.get("ratios", {})
    kpis = payload.get("kpis", {})
    info = payload.get("yfinance", {}).get("info", {})
    sentiment = payload.get("sentiment_analysis", {})
    risk = payload.get("risk_assessment", {})

    v = _valuation_score(ratios, info)
    f = _fundamental_score(ratios, kpis)
    s = _sentiment_score(sentiment)
    r = _risk_score_inv(risk)

    total = v + f + s + r
    breakdown = {
        "valuation_score": round(v, 2),
        "fundamental_score": round(f, 2),
        "sentiment_score": round(s, 2),
        "risk_inv_score": round(r, 2),
        "total": round(total, 2),
    }
    return total, breakdown


# ---------------------------------------------------------------------------
# IBM Granite reasoning
# ---------------------------------------------------------------------------

def _granite_reason(ticker: str, rec: str, breakdown: dict, payload: dict) -> Optional[str]:
    if not settings.ibm_watsonx_api_key:
        return None
    try:
        from ibm_watsonx_ai.foundation_models import ModelInference as Model  # type: ignore
        from ibm_watsonx_ai.metanames import GenTextParamsMetaNames  # type: ignore

        model = Model(
            model_id=settings.ibm_granite_model_id,
            credentials={"apikey": settings.ibm_watsonx_api_key, "url": settings.ibm_watsonx_url},
            project_id=settings.ibm_watsonx_project_id,
        )

        ratios = payload.get("ratios", {})
        risk = payload.get("risk_assessment", {})
        sentiment = payload.get("sentiment_analysis", {}).get("aggregate", {})
        info = payload.get("yfinance", {}).get("info", {})

        prompt = (
            f"You are a senior investment analyst. Explain in 3–4 sentences why {ticker} "
            f"({info.get('shortName', ticker)}) receives a '{rec}' recommendation.\n\n"
            f"Key data:\n"
            f"- Net Margin: {ratios.get('net_margin', 'N/A')}%\n"
            f"- Revenue Growth YoY: {ratios.get('revenue_growth_yoy', 'N/A')}%\n"
            f"- PE Ratio: {ratios.get('pe_ratio', 'N/A')}\n"
            f"- D/E Ratio: {ratios.get('debt_equity_ratio', 'N/A')}\n"
            f"- Overall Risk Score: {risk.get('overall_risk_score', 'N/A')} ({risk.get('risk_level', 'N/A')})\n"
            f"- News Sentiment: {sentiment.get('overall_sentiment', 'N/A')}\n"
            f"- Score Breakdown: {breakdown}\n\n"
            f"Explanation:"
        )

        params = {
            GenTextParamsMetaNames.MAX_NEW_TOKENS: 256,
            GenTextParamsMetaNames.TEMPERATURE: 0.2,
        }
        return model.generate_text(prompt=prompt, params=params).strip()
    except Exception as exc:
        logger.warning("Granite reasoning failed: %s", exc)
        return None


def _rule_based_reason(rec: str, breakdown: dict, payload: dict) -> str:
    ratios = payload.get("ratios", {})
    risk = payload.get("risk_assessment", {})
    sentiment = payload.get("sentiment_analysis", {}).get("aggregate", {})

    parts: list[str] = [f"Recommendation: {rec}. "]
    if ratios.get("net_margin"):
        parts.append(f"Net margin of {ratios['net_margin']:.1f}% indicates solid profitability. ")
    if ratios.get("revenue_growth_yoy"):
        parts.append(f"Revenue grew {ratios['revenue_growth_yoy']:.1f}% YoY. ")
    parts.append(
        f"Risk is assessed as {risk.get('risk_level', 'medium')} "
        f"(score: {risk.get('overall_risk_score', 50):.0f}/100). "
    )
    parts.append(
        f"Market sentiment is {sentiment.get('overall_sentiment', 'neutral')}. "
    )
    return "".join(parts)


# ---------------------------------------------------------------------------
# Investment horizon
# ---------------------------------------------------------------------------

def _horizon(rec: str) -> str:
    return {
        "Strong Buy": "long",
        "Buy": "medium",
        "Accumulate": "medium",
        "Hold": "medium",
        "Reduce": "short",
        "Sell": "short",
        "Strong Sell": "immediate",
    }.get(rec, "medium")


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class RecommendationAgent:
    """
    Sequential Task Agent – Step 10: Investment Recommendation.

    Synthesises all upstream signals into a final actionable recommendation
    with IBM Granite–powered explanation.
    """

    def run(self, payload: dict) -> dict:
        """
        Generate the final investment recommendation.

        Parameters
        ----------
        payload:
            Output from PredictionAgent.

        Returns
        -------
        dict
            Payload enriched with ``recommendation``.
        """
        ticker = payload.get("ticker", "UNKNOWN")
        logger.info("RecommendationAgent starting for ticker=%s", ticker)

        composite, breakdown = _compute_composite(payload)
        rec = _map_score_to_recommendation(composite)
        confidence = round(min(0.95, 0.4 + composite / 100 * 0.6), 4)

        # Try Granite for a natural-language explanation; fall back to rules
        reasoning = _granite_reason(ticker, rec, breakdown, payload) or _rule_based_reason(
            rec, breakdown, payload
        )

        risk = payload.get("risk_assessment", {})

        recommendation = {
            "ticker": ticker,
            "recommendation": rec,
            "confidence": confidence,
            "risk_level": risk.get("risk_level", "medium").lower(),
            "investment_horizon": _horizon(rec),
            "composite_score": round(composite, 2),
            "score_breakdown": breakdown,
            "reasoning": reasoning,
            "supporting_evidence": {
                "pe_ratio": payload.get("ratios", {}).get("pe_ratio"),
                "net_margin": payload.get("ratios", {}).get("net_margin"),
                "revenue_growth_yoy": payload.get("ratios", {}).get("revenue_growth_yoy"),
                "overall_risk_score": risk.get("overall_risk_score"),
                "news_sentiment": payload.get("sentiment_analysis", {})
                .get("aggregate", {})
                .get("overall_sentiment"),
                "short_term_outlook": payload.get("predictions", {})
                .get("short_term", {})
                .get("outlook"),
            },
        }

        logger.info(
            "RecommendationAgent completed for ticker=%s – %s (confidence=%.2f)",
            ticker,
            rec,
            confidence,
        )
        return {**payload, "recommendation": recommendation}

"""
agents/prediction_agent.py
--------------------------
Prediction Agent  –  Step 9

Responsibilities
----------------
* Generate Short-term (1–4 weeks), Medium-term (3–6 months), and
  Long-term (1–2 years) price outlooks.
* Predict overall market stance: Bullish / Neutral / Bearish.
* Use trend analysis (SMA, EMA, momentum), financial health, and sentiment
  as inputs—then invoke IBM Granite for a reasoned narrative.
* Return price target ranges and a confidence-weighted rationale.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

import numpy as np

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


# ---------------------------------------------------------------------------
# Technical analysis helpers  (pandas-free, uses raw OHLCV list)
# ---------------------------------------------------------------------------

def _sma(prices: list[float], window: int) -> Optional[float]:
    if len(prices) < window:
        return None
    return float(np.mean(prices[-window:]))


def _ema(prices: list[float], window: int) -> Optional[float]:
    if len(prices) < window:
        return None
    arr = np.array(prices[-window * 2:], dtype=float)
    k = 2 / (window + 1)
    ema = arr[0]
    for p in arr[1:]:
        ema = p * k + ema * (1 - k)
    return float(ema)


def _rsi(prices: list[float], window: int = 14) -> Optional[float]:
    if len(prices) < window + 1:
        return None
    deltas = np.diff(prices[-window - 1:])
    gains = deltas[deltas > 0]
    losses = -deltas[deltas < 0]
    avg_gain = float(np.mean(gains)) if len(gains) else 0.0
    avg_loss = float(np.mean(losses)) if len(losses) else 1e-9
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


def _momentum(prices: list[float], period: int = 20) -> Optional[float]:
    """Percentage price change over the last ``period`` bars."""
    if len(prices) < period + 1:
        return None
    return round((prices[-1] - prices[-period - 1]) / prices[-period - 1] * 100, 4)


def _extract_close_prices(history: list[dict]) -> list[float]:
    out: list[float] = []
    for rec in history:
        v = rec.get("Close") or rec.get("close")
        if v and float(v) > 0:
            out.append(float(v))
    return out


# ---------------------------------------------------------------------------
# Technical summary
# ---------------------------------------------------------------------------

def _technical_analysis(history: list[dict]) -> dict[str, Any]:
    closes = _extract_close_prices(history)
    if not closes:
        return {}
    current = closes[-1]
    sma20 = _sma(closes, 20)
    sma50 = _sma(closes, 50)
    sma200 = _sma(closes, 200)
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    rsi14 = _rsi(closes, 14)
    mom20 = _momentum(closes, 20)

    macd = (ema12 - ema26) if ema12 and ema26 else None

    signals: list[str] = []
    if sma20 and current > sma20:
        signals.append("price_above_sma20")
    if sma50 and current > sma50:
        signals.append("price_above_sma50")
    if sma200 and current > sma200:
        signals.append("price_above_sma200")
    if rsi14:
        if rsi14 > 70:
            signals.append("overbought_rsi")
        elif rsi14 < 30:
            signals.append("oversold_rsi")
    if macd and macd > 0:
        signals.append("positive_macd")

    bullish_count = sum(1 for s in signals if s in (
        "price_above_sma20", "price_above_sma50", "price_above_sma200", "positive_macd", "oversold_rsi"
    ))
    bearish_count = sum(1 for s in signals if s in ("overbought_rsi",))

    return {
        "current_price": current,
        "sma20": sma20,
        "sma50": sma50,
        "sma200": sma200,
        "ema12": ema12,
        "ema26": ema26,
        "macd": macd,
        "rsi14": rsi14,
        "momentum_20d": mom20,
        "signals": signals,
        "bullish_signal_count": bullish_count,
        "bearish_signal_count": bearish_count,
    }


# ---------------------------------------------------------------------------
# Granite LLM prediction
# ---------------------------------------------------------------------------

def _granite_predict(ticker: str, summary_text: str) -> Optional[dict[str, Any]]:
    if not settings.ibm_watsonx_api_key or not settings.ibm_watsonx_project_id:
        return None
    try:
        from ibm_watsonx_ai.foundation_models import ModelInference as Model  # type: ignore
        from ibm_watsonx_ai.metanames import GenTextParamsMetaNames  # type: ignore
        import json

        model = Model(
            model_id=settings.ibm_granite_model_id,
            credentials={"apikey": settings.ibm_watsonx_api_key, "url": settings.ibm_watsonx_url},
            project_id=settings.ibm_watsonx_project_id,
        )

        prompt = (
            "You are an expert equity analyst.\n"
            "Based on the following financial summary, generate price predictions.\n"
            "Respond with ONLY a JSON object with keys:\n"
            "  short_term_outlook: 'bullish' | 'neutral' | 'bearish'\n"
            "  medium_term_outlook: 'bullish' | 'neutral' | 'bearish'\n"
            "  long_term_outlook: 'bullish' | 'neutral' | 'bearish'\n"
            "  short_term_rationale: string\n"
            "  medium_term_rationale: string\n"
            "  long_term_rationale: string\n"
            "  confidence: float 0.0-1.0\n\n"
            f"COMPANY: {ticker}\n"
            f"SUMMARY:\n{summary_text[:1500]}\n\nJSON:"
        )

        params = {
            GenTextParamsMetaNames.MAX_NEW_TOKENS: 512,
            GenTextParamsMetaNames.TEMPERATURE: 0.1,
        }
        response = model.generate_text(prompt=prompt, params=params)
        clean = re.sub(r"```[a-z]*", "", response).strip().strip("`")
        return json.loads(clean)
    except Exception as exc:
        logger.warning("Granite prediction failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Rule-based fallback prediction
# ---------------------------------------------------------------------------

def _rule_based_prediction(ta: dict, risk_score: float, sentiment: str) -> dict[str, Any]:
    bullish = ta.get("bullish_signal_count", 0)
    bearish = ta.get("bearish_signal_count", 0)
    rsi = ta.get("rsi14") or 50

    score = bullish - bearish
    if sentiment == "positive":
        score += 1
    elif sentiment == "negative":
        score -= 1
    if risk_score < 40:
        score += 1
    elif risk_score > 65:
        score -= 1

    if score >= 2:
        st, mt, lt = "bullish", "bullish", "bullish"
    elif score >= 0:
        st, mt, lt = "neutral", "neutral", "neutral"
    else:
        st, mt, lt = "bearish", "bearish", "bearish"

    return {
        "short_term_outlook": st,
        "medium_term_outlook": mt,
        "long_term_outlook": lt,
        "short_term_rationale": f"Based on {bullish} bullish and {bearish} bearish technical signals; RSI={rsi}",
        "medium_term_rationale": "Trend continuation expected unless macro environment changes.",
        "long_term_rationale": "Long-term driven by fundamentals and earnings growth trajectory.",
        "confidence": max(0.4, min(0.85, 0.5 + score * 0.1)),
    }


# ---------------------------------------------------------------------------
# Price target estimation
# ---------------------------------------------------------------------------

def _price_targets(current: float, outlook: str, risk_score: float) -> dict[str, float]:
    volatility = risk_score / 200  # e.g. risk=50 → 25% range
    if outlook == "bullish":
        mid_mult = 1.10 + volatility * 0.2
    elif outlook == "bearish":
        mid_mult = 0.90 - volatility * 0.2
    else:
        mid_mult = 1.02

    low = round(current * (mid_mult - volatility), 2)
    mid = round(current * mid_mult, 2)
    high = round(current * (mid_mult + volatility), 2)
    return {"low": low, "mid": mid, "high": high}


# ---------------------------------------------------------------------------
# Build summary text for Granite prompt
# ---------------------------------------------------------------------------

def _build_summary(payload: dict, ta: dict) -> str:
    info = payload.get("yfinance", {}).get("info", {})
    kpis = payload.get("kpis", {})
    ratios = payload.get("ratios", {})
    risk = payload.get("risk_assessment", {})
    sentiment = payload.get("sentiment_analysis", {}).get("aggregate", {})

    lines = [
        f"Company: {info.get('shortName', payload.get('ticker'))}",
        f"Sector: {info.get('sector', 'N/A')} | Industry: {info.get('industry', 'N/A')}",
        f"Current Price: {ta.get('current_price', 'N/A')}",
        f"PE Ratio: {ratios.get('pe_ratio', 'N/A')} | PB: {ratios.get('pb_ratio', 'N/A')}",
        f"Revenue Growth YoY: {ratios.get('revenue_growth_yoy', 'N/A')}%",
        f"Net Margin: {ratios.get('net_margin', 'N/A')}% | ROE: {ratios.get('roe', 'N/A')}%",
        f"D/E Ratio: {ratios.get('debt_equity_ratio', 'N/A')}",
        f"Overall Risk Score: {risk.get('overall_risk_score', 'N/A')} ({risk.get('risk_level', 'N/A')})",
        f"News Sentiment: {sentiment.get('overall_sentiment', 'N/A')} (confidence={sentiment.get('average_confidence', 'N/A')})",
        f"RSI-14: {ta.get('rsi14', 'N/A')} | MACD: {ta.get('macd', 'N/A')}",
        f"Momentum 20d: {ta.get('momentum_20d', 'N/A')}%",
        f"Price vs SMA200: {'above' if ta.get('sma200') and ta.get('current_price', 0) > ta.get('sma200', 0) else 'below'}",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class PredictionAgent:
    """
    Sequential Task Agent – Step 9: Price & Trend Prediction.

    Produces short / medium / long-term outlooks with price targets.
    """

    def run(self, payload: dict) -> dict:
        """
        Generate predictions and attach them to ``payload``.

        Parameters
        ----------
        payload:
            Output from RiskAgent.

        Returns
        -------
        dict
            Payload enriched with ``predictions``.
        """
        ticker = payload.get("ticker", "UNKNOWN")
        logger.info("PredictionAgent starting for ticker=%s", ticker)

        history = payload.get("yfinance", {}).get("history", [])
        risk_score = payload.get("risk_assessment", {}).get("overall_risk_score", 50.0)
        sentiment = (
            payload.get("sentiment_analysis", {})
            .get("aggregate", {})
            .get("overall_sentiment", "neutral")
        )

        ta = _technical_analysis(history)
        current_price = ta.get("current_price", 0.0)

        # Attempt Granite first
        summary_text = _build_summary(payload, ta)
        granite_result = _granite_predict(ticker, summary_text)
        prediction_base = granite_result or _rule_based_prediction(ta, risk_score, sentiment)

        predictions = {
            "short_term": {
                "horizon": "1-4 weeks",
                "outlook": prediction_base.get("short_term_outlook", "neutral"),
                "rationale": prediction_base.get("short_term_rationale", ""),
                "price_target": _price_targets(
                    current_price,
                    prediction_base.get("short_term_outlook", "neutral"),
                    risk_score,
                ) if current_price else {},
                "confidence": prediction_base.get("confidence", 0.5),
            },
            "medium_term": {
                "horizon": "3-6 months",
                "outlook": prediction_base.get("medium_term_outlook", "neutral"),
                "rationale": prediction_base.get("medium_term_rationale", ""),
                "price_target": _price_targets(
                    current_price,
                    prediction_base.get("medium_term_outlook", "neutral"),
                    risk_score * 1.5,
                ) if current_price else {},
                "confidence": prediction_base.get("confidence", 0.5) * 0.85,
            },
            "long_term": {
                "horizon": "1-2 years",
                "outlook": prediction_base.get("long_term_outlook", "neutral"),
                "rationale": prediction_base.get("long_term_rationale", ""),
                "price_target": _price_targets(
                    current_price,
                    prediction_base.get("long_term_outlook", "neutral"),
                    risk_score * 2.5,
                ) if current_price else {},
                "confidence": prediction_base.get("confidence", 0.5) * 0.70,
            },
            "technical_analysis": ta,
        }

        logger.info(
            "PredictionAgent completed for ticker=%s – ST=%s MT=%s LT=%s",
            ticker,
            predictions["short_term"]["outlook"],
            predictions["medium_term"]["outlook"],
            predictions["long_term"]["outlook"],
        )
        return {**payload, "predictions": predictions}

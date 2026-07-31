"""
agents/sentiment_agent.py
--------------------------
Sentiment Analysis Agent  –  Step 7

Responsibilities
----------------
* Classify each news article as Positive / Neutral / Negative using
  IBM Granite (primary) with VaderSentiment as a lightweight fallback.
* Assign a confidence score (0–1) and a risk contribution score (0–100).
* Extract key financial events (earnings miss, product launch, merger, etc.).
* Compute an aggregate sentiment score for the company.
* Append ``sentiment_analysis`` to the pipeline payload.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_vader = SentimentIntensityAnalyzer()

# ---------------------------------------------------------------------------
# Key-event patterns  (extend freely)
# ---------------------------------------------------------------------------

_EVENT_PATTERNS: list[tuple[str, str]] = [
    (r"\bearnings? (miss|beat|surpass)\b", "earnings_event"),
    (r"\blawsuit|litigation|sued|class action\b", "legal_risk"),
    (r"\bmerger|acquisition|acquire|takeover|buyout\b", "ma_event"),
    (r"\bproduct launch|new product|released|announced\b", "product_launch"),
    (r"\blayoff|restructur|headcount reduction\b", "workforce_reduction"),
    (r"\bceo|cfo|executive|leadership change\b", "leadership_change"),
    (r"\bfda approval|drug approval|clinical trial\b", "regulatory_event"),
    (r"\bshare buyback|repurchase program\b", "buyback"),
    (r"\bdividend (increase|cut|suspension)\b", "dividend_change"),
    (r"\binvestigation|probe|sec fine\b", "regulatory_scrutiny"),
    (r"\bai announcement|ai partnership|generative ai\b", "ai_news"),
    (r"\bdowngrade|upgrade|price target\b", "analyst_action"),
]


def _extract_events(text: str) -> list[str]:
    text_lower = text.lower()
    found: list[str] = []
    for pattern, label in _EVENT_PATTERNS:
        if re.search(pattern, text_lower):
            found.append(label)
    return found


# ---------------------------------------------------------------------------
# Granite LLM sentiment
# ---------------------------------------------------------------------------

def _granite_sentiment(text: str) -> dict[str, Any] | None:
    """
    Call IBM Granite via watsonx.ai for nuanced sentiment classification.
    Returns None if the service is unavailable so the caller can fall back.
    """
    if not settings.ibm_watsonx_api_key or not settings.ibm_watsonx_project_id:
        return None

    try:
        from ibm_watsonx_ai.foundation_models import ModelInference as Model  # type: ignore
        from ibm_watsonx_ai.metanames import GenTextParamsMetaNames  # type: ignore

        model = Model(
            model_id=settings.ibm_granite_model_id,
            credentials={
                "apikey": settings.ibm_watsonx_api_key,
                "url": settings.ibm_watsonx_url,
            },
            project_id=settings.ibm_watsonx_project_id,
        )

        prompt = (
            "You are a financial sentiment analyst.\n"
            "Classify the following news headline/summary for an investment context.\n"
            "Respond with ONLY a JSON object with keys:\n"
            "  sentiment: 'positive' | 'neutral' | 'negative'\n"
            "  confidence: float 0.0-1.0\n"
            "  risk_score: float 0-100\n"
            "  key_events: list of strings\n"
            "  explanation: one sentence\n\n"
            f"TEXT: {text[:800]}\n\nJSON:"
        )

        params = {
            GenTextParamsMetaNames.MAX_NEW_TOKENS: 256,
            GenTextParamsMetaNames.TEMPERATURE: 0.05,
        }

        response = model.generate_text(prompt=prompt, params=params)
        import json
        # Strip markdown code fences if present
        clean = re.sub(r"```[a-z]*", "", response).strip().strip("`")
        return json.loads(clean)
    except Exception as exc:
        logger.warning("Granite sentiment failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# VaderSentiment fallback
# ---------------------------------------------------------------------------

def _vader_sentiment(text: str, key_events: list[str]) -> dict[str, Any]:
    scores = _vader.polarity_scores(text)
    compound = scores["compound"]

    if compound >= 0.05:
        sentiment = "positive"
        confidence = min(0.95, 0.5 + compound * 0.5)
    elif compound <= -0.05:
        sentiment = "negative"
        confidence = min(0.95, 0.5 + abs(compound) * 0.5)
    else:
        sentiment = "neutral"
        confidence = 0.6

    # Rudimentary risk score: negative + legal/regulatory events amplify
    risk_base = 50 if sentiment == "neutral" else (20 if sentiment == "positive" else 75)
    risk_bump = sum(15 for e in key_events if e in ("legal_risk", "regulatory_scrutiny", "workforce_reduction"))
    risk_score = min(100, risk_base + risk_bump)

    return {
        "sentiment": sentiment,
        "confidence": round(confidence, 4),
        "risk_score": float(risk_score),
        "key_events": key_events,
        "explanation": f"VADER compound={compound:.3f}",
    }


# ---------------------------------------------------------------------------
# Per-article analysis
# ---------------------------------------------------------------------------

def _analyse_article(article: dict) -> dict[str, Any]:
    text = f"{article.get('title', '')} {article.get('summary', '')}"
    key_events = _extract_events(text)

    result = _granite_sentiment(text) or _vader_sentiment(text, key_events)

    # Ensure key_events from regex are always included
    combined_events = list(set((result.get("key_events") or []) + key_events))
    result["key_events"] = combined_events
    result["article_id"] = article.get("id", "")
    result["title"] = article.get("title", "")
    return result


# ---------------------------------------------------------------------------
# Aggregate scoring
# ---------------------------------------------------------------------------

def _aggregate(results: list[dict]) -> dict[str, Any]:
    if not results:
        return {
            "overall_sentiment": "neutral",
            "average_confidence": 0.0,
            "average_risk_score": 50.0,
            "positive_count": 0,
            "neutral_count": 0,
            "negative_count": 0,
            "total_articles": 0,
            "key_events": [],
        }

    pos = sum(1 for r in results if r.get("sentiment") == "positive")
    neg = sum(1 for r in results if r.get("sentiment") == "negative")
    neu = len(results) - pos - neg

    avg_conf = sum(r.get("confidence", 0.5) for r in results) / len(results)
    avg_risk = sum(r.get("risk_score", 50) for r in results) / len(results)

    if pos > neg and pos > neu:
        overall = "positive"
    elif neg > pos and neg > neu:
        overall = "negative"
    else:
        overall = "neutral"

    all_events: list[str] = []
    for r in results:
        all_events.extend(r.get("key_events") or [])
    unique_events = list(set(all_events))

    return {
        "overall_sentiment": overall,
        "average_confidence": round(avg_conf, 4),
        "average_risk_score": round(avg_risk, 2),
        "positive_count": pos,
        "neutral_count": neu,
        "negative_count": neg,
        "total_articles": len(results),
        "key_events": unique_events,
    }


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class SentimentAgent:
    """
    Sequential Task Agent – Step 7: Sentiment Analysis.

    Analyses each news article and produces an aggregate sentiment summary.
    """

    def run(self, payload: dict) -> dict:
        """
        Analyse sentiment of news articles in ``payload``.

        Parameters
        ----------
        payload:
            Output from NewsAgent (must contain ``news`` list).

        Returns
        -------
        dict
            Payload enriched with ``sentiment_analysis``.
        """
        ticker = payload.get("ticker", "UNKNOWN")
        logger.info("SentimentAgent starting for ticker=%s", ticker)

        news = payload.get("news", [])
        article_results = [_analyse_article(a) for a in news]
        aggregate = _aggregate(article_results)

        sentiment_analysis = {
            "aggregate": aggregate,
            "articles": article_results,
        }

        logger.info(
            "SentimentAgent completed for ticker=%s – overall=%s",
            ticker,
            aggregate["overall_sentiment"],
        )
        return {**payload, "sentiment_analysis": sentiment_analysis}

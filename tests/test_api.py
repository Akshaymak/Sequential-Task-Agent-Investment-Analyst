"""
tests/test_api.py
-----------------
Integration tests for the FastAPI REST endpoints.
Uses httpx AsyncClient + in-memory cache population.
Run with:  pytest tests/test_api.py -v
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient, ASGITransport

from backend.main import app, _set_cached


# ---------------------------------------------------------------------------
# Minimal payload to seed the in-memory cache
# ---------------------------------------------------------------------------

def _build_mock_payload(ticker: str = "TSLA") -> dict:
    return {
        "ticker": ticker,
        "yfinance": {
            "info": {
                "shortName": f"{ticker} Inc.",
                "sector": "Technology",
                "industry": "Electric Vehicles",
                "regularMarketPrice": 250.0,
                "marketCap": 800_000_000_000,
            },
            "history": [
                {"Date": f"2024-01-{i+1:02d}", "Open": 245.0, "High": 260.0, "Low": 240.0, "Close": 250.0 + i, "Volume": 20_000_000}
                for i in range(30)
            ],
        },
        "validation_report": {"is_valid": True, "issues": [], "missing_fields": [], "warnings": []},
        "kpis": {"revenue": 100e9, "net_income": 10e9, "eps": 3.5, "market_cap": 800e9},
        "ratios": {"pe_ratio": 70.0, "net_margin": 10.0, "revenue_growth_yoy": 20.0, "gross_margin": 25.0},
        "competitor_analysis": {"peers": [], "comparison_table": [{"ticker": ticker, "name": f"{ticker} Inc.", "market_cap": 800e9, "revenue": 100e9, "net_margin": 10.0, "pe_ratio": 70.0}], "ranked": []},
        "news": [{"id": "1", "title": f"{ticker} hits record", "summary": "Great quarter.", "url": "https://example.com", "source": "Test", "published_at": "2024-01-01"}],
        "sentiment_analysis": {"aggregate": {"overall_sentiment": "positive", "average_confidence": 0.8, "average_risk_score": 30.0, "positive_count": 1, "neutral_count": 0, "negative_count": 0, "total_articles": 1, "key_events": []}, "articles": []},
        "risk_assessment": {"overall_risk_score": 45.0, "risk_level": "Medium", "dimensions": {}},
        "predictions": {
            "short_term": {"horizon": "1-4 weeks", "outlook": "bullish", "rationale": "test", "price_target": {"low": 240.0, "mid": 255.0, "high": 270.0}, "confidence": 0.7},
            "medium_term": {"horizon": "3-6 months", "outlook": "bullish", "rationale": "test", "price_target": {}, "confidence": 0.6},
            "long_term": {"horizon": "1-2 years", "outlook": "neutral", "rationale": "test", "price_target": {}, "confidence": 0.5},
        },
        "recommendation": {"ticker": ticker, "recommendation": "Buy", "confidence": 0.72, "risk_level": "medium", "investment_horizon": "medium", "reasoning": "Solid growth.", "composite_score": 66.0},
        "report_meta": {"html_path": None, "json_path": None, "pdf_path": None, "executive_summary": "Test summary.", "generated_at": "2024-01-01T00:00:00"},
    }


@pytest.fixture
def seeded_cache():
    """Pre-seed the cache so GET endpoints return data without running the pipeline."""
    ticker = "TSLA"
    _set_cached(ticker, _build_mock_payload(ticker))
    return ticker


@pytest.fixture
async def async_client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_health_ok(self, async_client):
        resp = await async_client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "version" in body


class TestDashboardEndpoint:
    @pytest.mark.asyncio
    async def test_dashboard_returns_data(self, async_client, seeded_cache):
        resp = await async_client.get(f"/dashboard/{seeded_cache}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ticker"] == seeded_cache
        assert "kpis" in body
        assert "recommendation" in body

    @pytest.mark.asyncio
    async def test_dashboard_404_unknown_ticker(self, async_client):
        resp = await async_client.get("/dashboard/XXXX_UNKNOWN")
        assert resp.status_code == 404


class TestHistoryEndpoint:
    @pytest.mark.asyncio
    async def test_history_returns_ohlcv(self, async_client, seeded_cache):
        resp = await async_client.get(f"/history/{seeded_cache}")
        assert resp.status_code == 200
        body = resp.json()
        assert "history" in body
        assert len(body["history"]) == 30


class TestNewsEndpoint:
    @pytest.mark.asyncio
    async def test_news_returns_articles(self, async_client, seeded_cache):
        resp = await async_client.get(f"/news/{seeded_cache}")
        assert resp.status_code == 200
        body = resp.json()
        assert "news" in body
        assert len(body["news"]) >= 1

    @pytest.mark.asyncio
    async def test_news_has_sentiment(self, async_client, seeded_cache):
        resp = await async_client.get(f"/news/{seeded_cache}")
        body = resp.json()
        assert body["sentiment"]["aggregate"]["overall_sentiment"] in ("positive", "neutral", "negative")


class TestRatiosEndpoint:
    @pytest.mark.asyncio
    async def test_ratios_returned(self, async_client, seeded_cache):
        resp = await async_client.get(f"/ratios/{seeded_cache}")
        assert resp.status_code == 200
        body = resp.json()
        assert "ratios" in body
        assert "kpis" in body


class TestRecommendationEndpoint:
    @pytest.mark.asyncio
    async def test_recommendation_returned(self, async_client, seeded_cache):
        resp = await async_client.get(f"/recommendation/{seeded_cache}")
        assert resp.status_code == 200
        body = resp.json()
        assert "recommendation" in body
        assert body["recommendation"] in (
            "Strong Buy", "Buy", "Accumulate", "Hold", "Reduce", "Sell", "Strong Sell"
        )


class TestComparisonEndpoint:
    @pytest.mark.asyncio
    async def test_comparison_returned(self, async_client, seeded_cache):
        resp = await async_client.get(f"/comparison/{seeded_cache}")
        assert resp.status_code == 200
        body = resp.json()
        assert "comparison_table" in body


class TestAnalyzeEndpoint:
    @pytest.mark.asyncio
    async def test_analyze_invalid_ticker(self, async_client):
        """
        An invalid ticker must be accepted by the schema (non-empty string)
        but the pipeline will fail and return HTTP 500 or succeed with empty
        data — either way the response must be a valid HTTP response, not an
        unhandled Python exception.
        """
        resp = await async_client.post("/analyze", json={"ticker": "XXXINVALID999"})
        # The endpoint should return a proper HTTP response (not crash the server)
        assert resp.status_code in (200, 422, 500)

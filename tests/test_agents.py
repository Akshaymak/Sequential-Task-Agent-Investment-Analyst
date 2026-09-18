"""
tests/test_agents.py
---------------------
Unit tests for all AI agents using mocked external APIs.
Run with:  pytest tests/ -v --cov=agents --cov=backend
"""

from __future__ import annotations

import pytest

from agents.validator import DataValidationAgent
from agents.ratio_agent import FinancialRatioAgent
from agents.sentiment_agent import SentimentAgent, _vader_sentiment, _extract_events
from agents.risk_agent import RiskAgent
from agents.recommendation_agent import RecommendationAgent
from agents.prediction_agent import PredictionAgent


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_yfinance_payload():
    """Minimal valid yfinance payload used across multiple tests."""
    return {
        "ticker": "AAPL",
        "timestamp": "2024-01-01T00:00:00",
        "yfinance": {
            "info": {
                "shortName": "Apple Inc.",
                "sector": "Technology",
                "industry": "Consumer Electronics",
                "currency": "USD",
                "financialCurrency": "USD",
                "regularMarketPrice": 182.50,
                "marketCap": 2_800_000_000_000,
                "trailingPE": 28.5,
                "forwardPE": 25.0,
                "priceToBook": 45.0,
                "pegRatio": 2.1,
                "dividendYield": 0.0053,
                "bookValue": 4.02,
                "beta": 1.2,
                "trailingEps": 6.43,
                "fiftyTwoWeekHigh": 199.62,
                "fiftyTwoWeekLow": 124.17,
                "payoutRatio": 0.15,
                "totalCash": 60_000_000_000,
                "totalDebt": 108_000_000_000,
                "freeCashflow": 100_000_000_000,
                "sharesOutstanding": 15_400_000_000,
                "ebitda": 125_000_000_000,
            },
            "history": [
                {"Date": f"2024-01-{i+1:02d}", "Open": 180.0, "High": 185.0, "Low": 178.0, "Close": 182.0 + i * 0.1, "Volume": 50_000_000}
                for i in range(200)
            ],
            "income_statement": {
                "Total Revenue": {"2023-09-30": 383_285_000_000, "2022-09-30": 394_328_000_000},
                "Net Income": {"2023-09-30": 96_995_000_000, "2022-09-30": 99_803_000_000},
                "Gross Profit": {"2023-09-30": 169_148_000_000, "2022-09-30": 170_782_000_000},
                "Operating Income": {"2023-09-30": 114_301_000_000, "2022-09-30": 119_437_000_000},
                "EBITDA": {"2023-09-30": 125_000_000_000},
            },
            "balance_sheet": {
                "Total Assets": {"2023-09-30": 352_583_000_000},
                "Total Liabilities Net Minority Interest": {"2023-09-30": 290_437_000_000},
                "Total Equity Gross Minority Interest": {"2023-09-30": 62_146_000_000},
                "Current Assets": {"2023-09-30": 143_566_000_000},
                "Current Liabilities": {"2023-09-30": 145_308_000_000},
                "Total Debt": {"2023-09-30": 111_088_000_000},
                "Cash And Cash Equivalents": {"2023-09-30": 29_965_000_000},
                "Inventory": {"2023-09-30": 6_331_000_000},
            },
            "cash_flow": {
                "Free Cash Flow": {"2023-09-30": 99_584_000_000},
                "Operating Cash Flow": {"2023-09-30": 113_634_000_000},
            },
        },
        "analyst_ratings": [],
        "earnings_history": [],
        "sec_filings": [],
    }


@pytest.fixture
def validated_payload(sample_yfinance_payload):
    validator = DataValidationAgent()
    return validator.run(sample_yfinance_payload)


@pytest.fixture
def enriched_payload(validated_payload):
    agent = FinancialRatioAgent()
    return agent.run(validated_payload)


@pytest.fixture
def full_payload(enriched_payload):
    """Payload with mocked competitor, news, sentiment, risk results."""
    payload = {
        **enriched_payload,
        "competitor_analysis": {"peers": ["MSFT"], "comparison_table": [], "ranked": []},
        "news": [
            {"id": "1", "title": "Apple reports record earnings", "summary": "Q4 results beat expectations.", "url": "https://example.com/1", "source": "NewsAPI", "published_at": "2024-01-01"},
            {"id": "2", "title": "Apple faces supply chain challenges", "summary": "Delays reported in Asia.", "url": "https://example.com/2", "source": "Marketaux", "published_at": "2024-01-02"},
        ],
    }
    # Run sentiment
    payload = SentimentAgent().run(payload)
    # Run risk
    payload = RiskAgent().run(payload)
    return payload


# ---------------------------------------------------------------------------
# Validation Agent Tests
# ---------------------------------------------------------------------------

class TestDataValidationAgent:
    def test_valid_payload_passes(self, sample_yfinance_payload):
        agent = DataValidationAgent()
        result = agent.run(sample_yfinance_payload)
        report = result["validation_report"]
        assert result["ticker"] == "AAPL"
        assert "validation_report" in result
        # Payload has all required fields so should be valid
        assert report["is_valid"] is True

    def test_missing_price_history(self, sample_yfinance_payload):
        sample_yfinance_payload["yfinance"]["history"] = []
        agent = DataValidationAgent()
        result = agent.run(sample_yfinance_payload)
        report = result["validation_report"]
        assert report["is_valid"] is False
        categories = [i["category"] for i in report["issues"]]
        assert "missing_data" in categories

    def test_currency_mismatch_warning(self, sample_yfinance_payload):
        sample_yfinance_payload["yfinance"]["info"]["financialCurrency"] = "EUR"
        agent = DataValidationAgent()
        result = agent.run(sample_yfinance_payload)
        categories = [i["category"] for i in result["validation_report"]["issues"]]
        assert "currency_mismatch" in categories

    def test_negative_market_cap_error(self, sample_yfinance_payload):
        sample_yfinance_payload["yfinance"]["info"]["marketCap"] = -1000
        agent = DataValidationAgent()
        result = agent.run(sample_yfinance_payload)
        categories = [i["category"] for i in result["validation_report"]["issues"]]
        assert "inconsistency" in categories


# ---------------------------------------------------------------------------
# Ratio Agent Tests
# ---------------------------------------------------------------------------

class TestFinancialRatioAgent:
    def test_kpis_extracted(self, validated_payload):
        agent = FinancialRatioAgent()
        result = agent.run(validated_payload)
        assert "kpis" in result
        assert "ratios" in result
        assert result["kpis"]["revenue"] == pytest.approx(383_285_000_000, rel=1e-3)
        assert result["kpis"]["net_income"] == pytest.approx(96_995_000_000, rel=1e-3)

    def test_ratios_computed(self, validated_payload):
        agent = FinancialRatioAgent()
        result = agent.run(validated_payload)
        ratios = result["ratios"]
        assert ratios["gross_margin"] is not None
        assert ratios["net_margin"] is not None
        assert ratios["current_ratio"] is not None

    def test_apple_net_margin_approx(self, validated_payload):
        agent = FinancialRatioAgent()
        result = agent.run(validated_payload)
        # Apple's net margin ≈ 25%
        assert 20 < result["ratios"]["net_margin"] < 30

    def test_safe_div_zero_denominator(self):
        from agents.ratio_agent import _safe_div
        assert _safe_div(100, 0) is None
        assert _safe_div(None, 5) is None
        assert _safe_div(10, 2) == pytest.approx(5.0)


# ---------------------------------------------------------------------------
# Sentiment Agent Tests
# ---------------------------------------------------------------------------

class TestSentimentAgent:
    def test_positive_headline(self):
        result = _vader_sentiment("Apple posts record quarterly profit, stock surges", [])
        assert result["sentiment"] == "positive"
        assert result["confidence"] > 0.5

    def test_negative_headline(self):
        result = _vader_sentiment("Apple faces massive lawsuit and regulatory investigation", ["legal_risk"])
        assert result["sentiment"] == "negative"

    def test_event_extraction(self):
        events = _extract_events("Apple faces a lawsuit over antitrust violation")
        assert "legal_risk" in events

    def test_aggregate_sentiment(self, full_payload):
        assert "sentiment_analysis" in full_payload
        agg = full_payload["sentiment_analysis"]["aggregate"]
        assert agg["total_articles"] == 2
        assert agg["overall_sentiment"] in ("positive", "neutral", "negative")


# ---------------------------------------------------------------------------
# Risk Agent Tests
# ---------------------------------------------------------------------------

class TestRiskAgent:
    def test_risk_score_in_range(self, full_payload):
        score = full_payload["risk_assessment"]["overall_risk_score"]
        assert 0 <= score <= 100

    def test_risk_level_label(self, full_payload):
        level = full_payload["risk_assessment"]["risk_level"]
        assert level in ("Low", "Medium", "High", "Very High")

    def test_dimensions_present(self, full_payload):
        dims = full_payload["risk_assessment"]["dimensions"]
        expected = {"liquidity", "market", "sector", "valuation", "debt", "news_sentiment", "macroeconomic", "earnings"}
        assert expected.issubset(dims.keys())


# ---------------------------------------------------------------------------
# Prediction Agent Tests
# ---------------------------------------------------------------------------

class TestPredictionAgent:
    def test_predictions_generated(self, full_payload):
        agent = PredictionAgent()
        result = agent.run(full_payload)
        preds = result["predictions"]
        assert "short_term" in preds
        assert "medium_term" in preds
        assert "long_term" in preds

    def test_outlook_values(self, full_payload):
        agent = PredictionAgent()
        result = agent.run(full_payload)
        for horizon in ("short_term", "medium_term", "long_term"):
            outlook = result["predictions"][horizon]["outlook"]
            assert outlook in ("bullish", "neutral", "bearish")

    def test_technical_analysis_included(self, full_payload):
        agent = PredictionAgent()
        result = agent.run(full_payload)
        ta = result["predictions"].get("technical_analysis", {})
        assert "current_price" in ta


# ---------------------------------------------------------------------------
# Recommendation Agent Tests
# ---------------------------------------------------------------------------

class TestRecommendationAgent:
    VALID_RECS = {"Strong Buy", "Buy", "Accumulate", "Hold", "Reduce", "Sell", "Strong Sell"}

    def test_recommendation_generated(self, full_payload):
        pred_agent = PredictionAgent()
        payload = pred_agent.run(full_payload)
        agent = RecommendationAgent()
        result = agent.run(payload)
        assert "recommendation" in result
        rec = result["recommendation"]
        assert rec["recommendation"] in self.VALID_RECS

    def test_confidence_in_range(self, full_payload):
        pred_agent = PredictionAgent()
        payload = pred_agent.run(full_payload)
        agent = RecommendationAgent()
        result = agent.run(payload)
        conf = result["recommendation"]["confidence"]
        assert 0.0 <= conf <= 1.0

    def test_reasoning_is_str(self, full_payload):
        pred_agent = PredictionAgent()
        payload = pred_agent.run(full_payload)
        agent = RecommendationAgent()
        result = agent.run(payload)
        assert isinstance(result["recommendation"]["reasoning"], str)
        assert len(result["recommendation"]["reasoning"]) > 10


# ---------------------------------------------------------------------------
# News Agent Tests
# ---------------------------------------------------------------------------

# Minimal RSS XML bodies for mocking
_YAHOO_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>Apple smashes earnings expectations</title>
    <link>https://finance.yahoo.com/news/apple-earnings</link>
    <description>Apple Inc reported record revenue this quarter.</description>
    <pubDate>Mon, 01 Jan 2024 10:00:00 +0000</pubDate>
  </item>
  <item>
    <title>Apple supply chain update</title>
    <link>https://finance.yahoo.com/news/apple-supply</link>
    <description>Analysts weigh in on supply risks.</description>
    <pubDate>Tue, 02 Jan 2024 08:00:00 +0000</pubDate>
  </item>
</channel></rss>"""

_GNEWS_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>Apple stock hits all-time high - Reuters</title>
    <link>https://news.google.com/articles/apple-ath</link>
    <description>Shares surged after strong iPhone sales data.</description>
    <pubDate>Mon, 01 Jan 2024 12:00:00 GMT</pubDate>
  </item>
</channel></rss>"""


class TestNewsAgent:
    """Tests for the NewsAgent RSS fallback (no API keys required)."""

    @pytest.mark.asyncio
    async def test_rss_fallback_returns_articles(self):
        """When no API keys are set the RSS fallback should return articles."""
        import httpx
        import respx
        from agents.news_agent import NewsAgent

        with respx.mock(assert_all_called=False) as mock:
            mock.get(url__regex=r"feeds\.finance\.yahoo\.com").mock(
                return_value=httpx.Response(200, text=_YAHOO_RSS, headers={"content-type": "application/rss+xml"})
            )
            mock.get(url__regex=r"news\.google\.com").mock(
                return_value=httpx.Response(200, text=_GNEWS_RSS, headers={"content-type": "application/rss+xml"})
            )

            payload = {
                "ticker": "AAPL",
                "yfinance": {"info": {"shortName": "Apple Inc."}},
            }
            result = await NewsAgent().run(payload)

        articles = result.get("news", [])
        assert len(articles) >= 1
        titles = [a["title"] for a in articles]
        assert any("Apple" in t for t in titles)

    @pytest.mark.asyncio
    async def test_rss_fallback_deduplicates(self):
        """Duplicate titles across Yahoo and Google News should be removed."""
        import httpx
        import respx

        # Same title in both feeds
        dup_rss = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>Apple smashes earnings expectations</title>
    <link>https://example.com/dup</link>
    <description>Dup.</description>
    <pubDate>Mon, 01 Jan 2024 10:00:00 +0000</pubDate>
  </item>
</channel></rss>"""

        from agents.news_agent import NewsAgent

        with respx.mock(assert_all_called=False) as mock:
            mock.get(url__regex=r"feeds\.finance\.yahoo\.com").mock(
                return_value=httpx.Response(200, text=dup_rss)
            )
            mock.get(url__regex=r"news\.google\.com").mock(
                return_value=httpx.Response(200, text=dup_rss)
            )

            payload = {"ticker": "AAPL", "yfinance": {"info": {"shortName": "Apple Inc."}}}
            result = await NewsAgent().run(payload)

        # Both feeds had identical titles — only one should survive dedup
        assert len(result["news"]) == 1

    @pytest.mark.asyncio
    async def test_rss_fallback_survives_network_error(self):
        """A network error on both RSS endpoints should return an empty news list, not raise."""
        import httpx
        import respx
        from agents.news_agent import NewsAgent

        with respx.mock(assert_all_called=False) as mock:
            mock.get(url__regex=r"feeds\.finance\.yahoo\.com").mock(
                side_effect=httpx.ConnectError("timeout")
            )
            mock.get(url__regex=r"news\.google\.com").mock(
                side_effect=httpx.ConnectError("timeout")
            )

            payload = {"ticker": "AAPL", "yfinance": {"info": {"shortName": "Apple Inc."}}}
            result = await NewsAgent().run(payload)

        assert "news" in result
        assert isinstance(result["news"], list)

    @pytest.mark.asyncio
    async def test_placeholder_api_keys_use_rss_fallback(self, monkeypatch):
        """Placeholder API keys should be treated as unset so RSS fallback still runs."""
        import httpx
        import respx
        from agents import news_agent

        monkeypatch.setattr(news_agent.settings, "newsapi_key", "CHANGE_ME_NEWSAPI_KEY")
        monkeypatch.setattr(news_agent.settings, "marketaux_api_key", "CHANGE_ME_MARKETAUX_KEY")

        with respx.mock(assert_all_called=False) as mock:
            newsapi_route = mock.get(url__regex=r"newsapi\.org").mock(
                return_value=httpx.Response(200, json={"articles": []})
            )
            marketaux_route = mock.get(url__regex=r"api\.marketaux\.com").mock(
                return_value=httpx.Response(200, json={"data": []})
            )
            mock.get(url__regex=r"feeds\.finance\.yahoo\.com").mock(
                return_value=httpx.Response(200, text=_YAHOO_RSS)
            )
            mock.get(url__regex=r"news\.google\.com").mock(
                return_value=httpx.Response(200, text=_GNEWS_RSS)
            )

            payload = {"ticker": "AAPL", "yfinance": {"info": {"shortName": "Apple Inc."}}}
            result = await news_agent.NewsAgent().run(payload)

        assert newsapi_route.called is False
        assert marketaux_route.called is False
        assert len(result["news"]) >= 1

    @pytest.mark.asyncio
    async def test_google_news_strips_source_from_title(self):
        """Source names appended by Google News (e.g. 'Title - Reuters') should be split out."""
        import httpx
        import respx
        from agents.news_agent import _fetch_google_news_rss

        with respx.mock() as mock:
            mock.get(url__regex=r"news\.google\.com").mock(
                return_value=httpx.Response(200, text=_GNEWS_RSS)
            )
            async with httpx.AsyncClient() as client:
                articles = await _fetch_google_news_rss("AAPL", "Apple Inc.", client)

        assert len(articles) == 1
        assert articles[0]["title"] == "Apple stock hits all-time high"
        assert articles[0]["source"] == "Reuters"

"""
agents/news_agent.py
--------------------
Market News Agent  –  Step 6

Responsibilities
----------------
* Fetch company, industry, CEO, and macro news from NewsAPI and Marketaux.
* Fall back to Yahoo Finance RSS + Google News RSS when no API keys are configured.
* Deduplicate articles by URL and title similarity.
* Rank articles by recency and relevance score.
* Return a clean list of news items for the Sentiment Agent.
"""

from __future__ import annotations

import hashlib
import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_RETRY = dict(
    retry=retry_if_exception_type((httpx.HTTPError, Exception)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=False,
)

_MAX_ARTICLES = 30
_DEDUP_THRESHOLD = 0.8   # Jaccard similarity threshold for title dedup


def _has_real_api_key(value: str) -> bool:
    key = (value or "").strip()
    return bool(key) and not key.upper().startswith("CHANGE_ME")


# ---------------------------------------------------------------------------
# Deduplication helpers
# ---------------------------------------------------------------------------

def _title_tokens(title: str) -> set[str]:
    return set(title.lower().split())


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _dedup(articles: list[dict]) -> list[dict]:
    """Remove near-duplicate articles by URL identity and title Jaccard similarity."""
    seen_urls: set[str] = set()
    seen_titles: list[set[str]] = []
    out: list[dict] = []
    for art in articles:
        url = art.get("url", "")
        if url and url in seen_urls:
            continue
        tokens = _title_tokens(art.get("title", ""))
        if any(_jaccard(tokens, t) >= _DEDUP_THRESHOLD for t in seen_titles):
            continue
        seen_urls.add(url)
        seen_titles.append(tokens)
        out.append(art)
    return out


def _article_id(title: str, url: str) -> str:
    raw = f"{title}{url}".encode()
    return hashlib.md5(raw).hexdigest()


# ---------------------------------------------------------------------------
# NewsAPI
# ---------------------------------------------------------------------------

@retry(**_RETRY)
async def _fetch_newsapi(ticker: str, company_name: str, client: httpx.AsyncClient) -> list[dict]:
    if not _has_real_api_key(settings.newsapi_key):
        return []
    from_date = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    query = f'"{company_name}" OR "{ticker}" stock'
    resp = await client.get(
        f"{settings.newsapi_base_url}/everything",
        params={
            "q": query,
            "from": from_date,
            "sortBy": "relevancy",
            "language": "en",
            "pageSize": 20,
            "apiKey": settings.newsapi_key,
        },
        timeout=15,
    )
    if resp.status_code != 200:
        logger.warning("NewsAPI returned %d for ticker=%s", resp.status_code, ticker)
        return []
    articles = resp.json().get("articles", [])
    return [
        {
            "id": _article_id(a.get("title", ""), a.get("url", "")),
            "title": a.get("title", ""),
            "summary": a.get("description", ""),
            "url": a.get("url", ""),
            "source": a.get("source", {}).get("name", "newsapi"),
            "published_at": a.get("publishedAt", ""),
            "relevance_score": 0.7,
        }
        for a in articles
        if a.get("title")
    ]


# ---------------------------------------------------------------------------
# Marketaux
# ---------------------------------------------------------------------------

@retry(**_RETRY)
async def _fetch_marketaux(ticker: str, client: httpx.AsyncClient) -> list[dict]:
    if not _has_real_api_key(settings.marketaux_api_key):
        return []
    resp = await client.get(
        f"{settings.marketaux_base_url}/news/all",
        params={
            "symbols": ticker,
            "filter_entities": "true",
            "language": "en",
            "limit": 20,
            "api_token": settings.marketaux_api_key,
        },
        timeout=15,
    )
    if resp.status_code != 200:
        logger.warning("Marketaux returned %d for ticker=%s", resp.status_code, ticker)
        return []
    data = resp.json().get("data", [])
    return [
        {
            "id": _article_id(a.get("title", ""), a.get("url", "")),
            "title": a.get("title", ""),
            "summary": a.get("description", ""),
            "url": a.get("url", ""),
            "source": a.get("source", "marketaux"),
            "published_at": a.get("published_at", ""),
            "relevance_score": a.get("relevance_score", 0.5),
        }
        for a in data
        if a.get("title")
    ]


# ---------------------------------------------------------------------------
# Free RSS fallback (no API key required)
# ---------------------------------------------------------------------------

async def _fetch_yahoo_rss(ticker: str, client: httpx.AsyncClient) -> list[dict]:
    """Fetch news from Yahoo Finance's public RSS feed (no key required)."""
    # Strip exchange suffix for Yahoo RSS (e.g. RELIANCE.NS → RELIANCE)
    base_ticker = ticker.split(".")[0]
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={base_ticker}&region=US&lang=en-US"
    try:
        resp = await client.get(url, timeout=15, follow_redirects=True)
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        items = root.findall("./channel/item")
        articles = []
        for item in items[:20]:
            title = (item.findtext("title") or "").strip()
            link  = (item.findtext("link")  or "").strip()
            desc  = (item.findtext("description") or "").strip()
            pub   = (item.findtext("pubDate") or "").strip()
            if not title:
                continue
            # Parse pubDate to ISO format best-effort
            pub_iso = ""
            try:
                pub_iso = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %z").isoformat()
            except Exception:
                pub_iso = pub
            articles.append({
                "id": _article_id(title, link),
                "title": title,
                "summary": desc,
                "url": link,
                "source": "Yahoo Finance",
                "published_at": pub_iso,
                "relevance_score": 0.6,
            })
        return articles
    except Exception as exc:
        logger.warning("Yahoo Finance RSS failed for %s: %s", ticker, exc)
        return []


async def _fetch_google_news_rss(ticker: str, company_name: str, client: httpx.AsyncClient) -> list[dict]:
    """Fetch news from Google News RSS (no key required)."""
    query = quote_plus(f"{company_name} stock {ticker}")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
    try:
        resp = await client.get(url, timeout=15, follow_redirects=True)
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        items = root.findall("./channel/item")
        articles = []
        for item in items[:20]:
            title = (item.findtext("title") or "").strip()
            link  = (item.findtext("link")  or "").strip()
            desc  = (item.findtext("description") or "").strip()
            pub   = (item.findtext("pubDate") or "").strip()
            if not title:
                continue
            pub_iso = ""
            try:
                pub_iso = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z").isoformat()
            except Exception:
                pub_iso = pub
            # Google News titles often contain the source after " - "; strip it for a cleaner title
            source = "Google News"
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                title = parts[0].strip()
                source = parts[1].strip()
            articles.append({
                "id": _article_id(title, link),
                "title": title,
                "summary": desc,
                "url": link,
                "source": source,
                "published_at": pub_iso,
                "relevance_score": 0.5,
            })
        return articles
    except Exception as exc:
        logger.warning("Google News RSS failed for %s: %s", ticker, exc)
        return []


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class NewsAgent:
    """
    Sequential Task Agent – Step 6: Market News Collection.

    Fetches, deduplicates, and ranks news articles for a ticker.
    Falls back to free RSS feeds when no API keys are configured.
    """

    async def run(self, payload: dict) -> dict:
        """
        Fetch and attach news to ``payload``.

        Parameters
        ----------
        payload:
            Output from CompetitorAgent (or FinancialRatioAgent if competitor step skipped).

        Returns
        -------
        dict
            Payload enriched with ``news`` key (list of article dicts).
        """
        ticker = payload.get("ticker", "UNKNOWN")
        company_name = (
            payload.get("yfinance", {})
            .get("info", {})
            .get("shortName", ticker)
        )
        logger.info("NewsAgent starting for ticker=%s", ticker)

        async with httpx.AsyncClient() as client:
            newsapi_articles    = await _fetch_newsapi(ticker, company_name, client)
            marketaux_articles  = await _fetch_marketaux(ticker, client)

            # If both paid sources returned nothing, fall back to free RSS feeds
            if not newsapi_articles and not marketaux_articles:
                logger.info("No paid news sources configured for %s — using RSS fallback", ticker)
                yahoo_articles, gnews_articles = await _fetch_yahoo_rss(
                    ticker, client
                ), await _fetch_google_news_rss(ticker, company_name, client)
                combined = yahoo_articles + gnews_articles
            else:
                combined = newsapi_articles + marketaux_articles

        deduped = _dedup(combined)

        # Sort: relevance score desc, then newest first
        deduped.sort(
            key=lambda a: (
                -(a.get("relevance_score") or 0),
                a.get("published_at", ""),
            )
        )

        top_news = deduped[:_MAX_ARTICLES]
        logger.info("NewsAgent collected %d articles for ticker=%s", len(top_news), ticker)
        return {**payload, "news": top_news}

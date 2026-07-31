"""
agents/report_agent.py
----------------------
Report Generation Agent  –  Step 11

Responsibilities
----------------
* Produce an HTML, PDF, and JSON report from the full analysis payload.
* Generate an executive summary using IBM Granite (or rule-based fallback).
* Embed Plotly charts as self-contained HTML figures.
* Save files to the ``reports/`` directory and register metadata.
* Append ``report_meta`` to the pipeline payload.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, BaseLoader
from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

REPORTS_DIR = Path(settings.reports_dir)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Granite executive summary
# ---------------------------------------------------------------------------

def _granite_executive_summary(payload: dict) -> str | None:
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
        rec = payload.get("recommendation", {})
        risk = payload.get("risk_assessment", {})
        sentiment = payload.get("sentiment_analysis", {}).get("aggregate", {})
        info = payload.get("yfinance", {}).get("info", {})
        ratios = payload.get("ratios", {})

        prompt = (
            "You are a senior investment analyst writing an executive summary for a report.\n"
            "Write 4-5 sentences covering: financial health, key risks, market sentiment, "
            "and investment recommendation.\n\n"
            f"Company: {info.get('shortName', payload.get('ticker'))}\n"
            f"Recommendation: {rec.get('recommendation', 'N/A')} (confidence={rec.get('confidence', 'N/A')})\n"
            f"Risk: {risk.get('risk_level', 'N/A')} (score={risk.get('overall_risk_score', 'N/A')})\n"
            f"Sentiment: {sentiment.get('overall_sentiment', 'N/A')}\n"
            f"Net Margin: {ratios.get('net_margin', 'N/A')}%\n"
            f"Revenue Growth YoY: {ratios.get('revenue_growth_yoy', 'N/A')}%\n\n"
            "Executive Summary:"
        )
        params = {GenTextParamsMetaNames.MAX_NEW_TOKENS: 300, GenTextParamsMetaNames.TEMPERATURE: 0.2}
        return model.generate_text(prompt=prompt, params=params).strip()
    except Exception as exc:
        logger.warning("Granite executive summary failed: %s", exc)
        return None


def _rule_based_summary(payload: dict) -> str:
    info = payload.get("yfinance", {}).get("info", {})
    rec = payload.get("recommendation", {})
    risk = payload.get("risk_assessment", {})
    sentiment = payload.get("sentiment_analysis", {}).get("aggregate", {})
    ratios = payload.get("ratios", {})
    name = info.get("shortName", payload.get("ticker", "the company"))

    return (
        f"{name} is rated as a {rec.get('recommendation', 'Hold')} with "
        f"confidence {rec.get('confidence', 0):.0%}. "
        f"The company demonstrates a net margin of {ratios.get('net_margin', 'N/A')}% "
        f"and revenue growth of {ratios.get('revenue_growth_yoy', 'N/A')}% YoY. "
        f"Overall risk is assessed as {risk.get('risk_level', 'medium')} "
        f"(score {risk.get('overall_risk_score', 50):.0f}/100). "
        f"Market sentiment around recent news is {sentiment.get('overall_sentiment', 'neutral')}. "
        f"Investment horizon: {rec.get('investment_horizon', 'medium')}-term."
    )


# ---------------------------------------------------------------------------
# Plotly chart generation (returns inline HTML snippets)
# ---------------------------------------------------------------------------

def _candlestick_chart(history: list[dict]) -> str:
    try:
        import plotly.graph_objects as go  # type: ignore

        dates = [r.get("Date") or r.get("Datetime") for r in history]
        opens = [r.get("Open") for r in history]
        highs = [r.get("High") for r in history]
        lows = [r.get("Low") for r in history]
        closes = [r.get("Close") for r in history]

        fig = go.Figure(
            data=[go.Candlestick(x=dates, open=opens, high=highs, low=lows, close=closes, name="OHLC")]
        )
        fig.update_layout(
            title="Price History (1 Year)",
            xaxis_title="Date",
            yaxis_title="Price",
            template="plotly_white",
            height=400,
        )
        return fig.to_html(full_html=False, include_plotlyjs="cdn")
    except Exception as exc:
        logger.warning("Candlestick chart failed: %s", exc)
        return "<p>Chart unavailable.</p>"


def _risk_gauge(risk_score: float) -> str:
    try:
        import plotly.graph_objects as go  # type: ignore

        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=risk_score,
                title={"text": "Overall Risk Score"},
                gauge={
                    "axis": {"range": [0, 100]},
                    "bar": {"color": "darkblue"},
                    "steps": [
                        {"range": [0, 25], "color": "#22c55e"},
                        {"range": [25, 50], "color": "#eab308"},
                        {"range": [50, 75], "color": "#f97316"},
                        {"range": [75, 100], "color": "#ef4444"},
                    ],
                },
            )
        )
        fig.update_layout(height=250, template="plotly_white")
        return fig.to_html(full_html=False, include_plotlyjs=False)
    except Exception as exc:
        logger.warning("Risk gauge chart failed: %s", exc)
        return "<p>Risk gauge unavailable.</p>"


def _competitor_bar(comparison_table: list[dict]) -> str:
    try:
        import plotly.graph_objects as go  # type: ignore

        tickers = [r.get("ticker", "") for r in comparison_table]
        revenues = [r.get("revenue") or 0 for r in comparison_table]
        fig = go.Figure(go.Bar(x=tickers, y=revenues, name="Revenue"))
        fig.update_layout(title="Competitor Revenue Comparison", template="plotly_white", height=300)
        return fig.to_html(full_html=False, include_plotlyjs=False)
    except Exception as exc:
        logger.warning("Competitor bar chart failed: %s", exc)
        return "<p>Competitor chart unavailable.</p>"


# ---------------------------------------------------------------------------
# HTML Report Template
# ---------------------------------------------------------------------------

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<title>Investment Report – {{ ticker }}</title>
<style>
  body { font-family: -apple-system, 'Segoe UI', sans-serif; max-width: 900px; margin: 40px auto; color: #1f2328; line-height:1.6; }
  h1 { color: #1d4ed8; } h2 { color: #374151; border-bottom: 1px solid #e5e7eb; padding-bottom: 6px; }
  .card { background: #f7f8fa; border: 1px solid #e5e7eb; border-radius: 8px; padding: 18px 22px; margin-bottom: 18px; }
  .rec-badge { display:inline-block; padding:6px 18px; border-radius:20px; font-weight:600; font-size:1.1rem; }
  .Strong.Buy,.Buy,.Accumulate { background:#dcfce7; color:#166534; }
  .Hold { background:#fef9c3; color:#854d0e; }
  .Reduce,.Sell,.Strong.Sell { background:#fee2e2; color:#991b1b; }
  table { width:100%; border-collapse:collapse; font-size:0.9rem; }
  th { background:#f1f5f9; text-align:left; padding:8px 12px; }
  td { padding:7px 12px; border-bottom:1px solid #e5e7eb; }
  .muted { color:#57606a; font-size:0.85rem; }
  footer { margin-top: 40px; padding-top: 10px; border-top: 1px solid #e5e7eb; text-align: center; color: #57606a; font-size: 0.75rem; }
  @media print {
    body { margin: 0; max-width: 100%; }
    .card { break-inside: avoid; border: 1px solid #ccc; }
    a { color: inherit; text-decoration: none; }
  }
</style>
</head>
<body>
<h1>{{ company_name }} ({{ ticker }}) — Investment Report</h1>
<p class="muted">Generated: {{ timestamp }}</p>

<div class="card">
  <h2>Executive Summary</h2>
  <p>{{ executive_summary }}</p>
</div>

<div class="card">
  <h2>Recommendation</h2>
  <span class="rec-badge {{ rec_class }}">{{ recommendation }}</span>
  <p>Confidence: <strong>{{ confidence }}</strong> &nbsp;|&nbsp; Risk Level: <strong>{{ risk_level }}</strong> &nbsp;|&nbsp; Horizon: <strong>{{ horizon }}</strong></p>
  <p>{{ reasoning }}</p>
</div>

<div class="card">
  <h2>Price History</h2>
  {{ candlestick_chart }}
</div>

<div class="card">
  <h2>Risk Assessment</h2>
  {{ risk_gauge }}
  <table>
    <tr><th>Dimension</th><th>Score</th><th>Note</th></tr>
    {% for dim, data in risk_dimensions.items() %}
    <tr><td>{{ dim.replace('_',' ').title() }}</td><td>{{ data.score }}</td><td>{{ data.note }}</td></tr>
    {% endfor %}
  </table>
</div>

<div class="card">
  <h2>Key Financial Ratios</h2>
  <table>
    <tr><th>Metric</th><th>Value</th></tr>
    {% for k, v in ratios.items() %}
    {% if v is not none %}<tr><td>{{ k.replace('_',' ').title() }}</td><td>{{ v }}</td></tr>{% endif %}
    {% endfor %}
  </table>
</div>

<div class="card">
  <h2>Competitor Comparison</h2>
  {{ competitor_chart }}
  <table>
    <tr><th>Ticker</th><th>Market Cap</th><th>Revenue</th><th>Net Margin</th><th>PE</th></tr>
    {% for row in competitor_rows %}
    <tr>
      <td><strong>{{ row.ticker }}</strong></td>
      <td>{{ row.market_cap }}</td>
      <td>{{ row.revenue }}</td>
      <td>{{ row.net_margin }}</td>
      <td>{{ row.pe_ratio }}</td>
    </tr>
    {% endfor %}
  </table>
</div>

<div class="card">
  <h2>Latest News & Sentiment</h2>
  <p>Overall Sentiment: <strong>{{ sentiment_overall }}</strong> ({{ sentiment_confidence }} confidence)</p>
  <ul>
    {% for article in top_news %}
    <li><a href="{{ article.url }}">{{ article.title }}</a> <span class="muted">— {{ article.source }}</span></li>
    {% endfor %}
  </ul>
</div>

<div class="card">
  <h2>Price Predictions</h2>
  <table>
    <tr><th>Horizon</th><th>Outlook</th><th>Target Low</th><th>Target Mid</th><th>Target High</th><th>Confidence</th></tr>
    {% for horizon, pred in predictions.items() %}
    {% if horizon != 'technical_analysis' %}
    <tr>
      <td>{{ horizon.replace('_',' ').title() }}</td>
      <td>{{ pred.outlook }}</td>
      <td>{{ pred.price_target.get('low', 'N/A') }}</td>
      <td>{{ pred.price_target.get('mid', 'N/A') }}</td>
      <td>{{ pred.price_target.get('high', 'N/A') }}</td>
      <td>{{ '%.0f%%' % (pred.confidence * 100) }}</td>
    </tr>
    {% endif %}
    {% endfor %}
  </table>
</div>

<footer>Investment Analyst Agent v{{ version }} &nbsp;|&nbsp; IBM Granite + Langflow &nbsp;|&nbsp; Made with IBM Bob</footer>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Public Agent Interface
# ---------------------------------------------------------------------------

class ReportAgent:
    """
    Sequential Task Agent – Step 11: Report Generation.

    Generates HTML, PDF (if wkhtmltopdf available), and JSON reports.
    """

    def run(self, payload: dict) -> dict:
        """
        Generate and save reports for the analysis in ``payload``.

        Parameters
        ----------
        payload:
            Full pipeline payload from RecommendationAgent.

        Returns
        -------
        dict
            Payload enriched with ``report_meta``.
        """
        ticker = payload.get("ticker", "UNKNOWN")
        logger.info("ReportAgent starting for ticker=%s", ticker)

        info = payload.get("yfinance", {}).get("info", {})
        rec = payload.get("recommendation", {})
        risk = payload.get("risk_assessment", {})
        sentiment = payload.get("sentiment_analysis", {})
        news = payload.get("news", [])
        ratios = payload.get("ratios", {})
        predictions = payload.get("predictions", {})
        competitor = payload.get("competitor_analysis", {})
        history = payload.get("yfinance", {}).get("history", [])

        exec_summary = _granite_executive_summary(payload) or _rule_based_summary(payload)

        # Build template context
        rec_label = rec.get("recommendation", "Hold")
        rec_class = rec_label.replace(" ", ".")
        context = {
            "ticker": ticker,
            "company_name": info.get("shortName", ticker),
            "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            "version": settings.app_version,
            "executive_summary": exec_summary,
            "recommendation": rec_label,
            "rec_class": rec_class,
            "confidence": f"{rec.get('confidence', 0):.0%}",
            "risk_level": risk.get("risk_level", "N/A"),
            "horizon": rec.get("investment_horizon", "N/A"),
            "reasoning": rec.get("reasoning", ""),
            "candlestick_chart": _candlestick_chart(history),
            "risk_gauge": _risk_gauge(risk.get("overall_risk_score", 50)),
            "risk_dimensions": risk.get("dimensions", {}),
            "ratios": ratios,
            "competitor_chart": _competitor_bar(competitor.get("comparison_table", [])),
            "competitor_rows": competitor.get("comparison_table", []),
            "sentiment_overall": sentiment.get("aggregate", {}).get("overall_sentiment", "neutral"),
            "sentiment_confidence": f"{sentiment.get('aggregate', {}).get('average_confidence', 0):.0%}",
            "top_news": news[:10],
            "predictions": predictions,
        }

        env = Environment(loader=BaseLoader())
        template = env.from_string(_HTML_TEMPLATE)
        html_content = template.render(**context)

        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        base_name = f"{ticker}_{ts}"
        html_path = REPORTS_DIR / f"{base_name}.html"
        json_path = REPORTS_DIR / f"{base_name}.json"
        pdf_path = None

        # Write HTML
        html_path.write_text(html_content, encoding="utf-8")

        # Write JSON (strip raw price history for size)
        json_payload = {k: v for k, v in payload.items() if k != "yfinance"}
        json_path.write_text(
            json.dumps(json_payload, indent=2, default=str), encoding="utf-8"
        )

        # Try PDF export via pdfkit
        try:
            import pdfkit  # type: ignore
            pdf_path = REPORTS_DIR / f"{base_name}.pdf"
            pdfkit_opts = {"quiet": ""}
            if Path(settings.wkhtmltopdf_path).exists():
                config = pdfkit.configuration(wkhtmltopdf=settings.wkhtmltopdf_path)
                pdfkit.from_string(html_content, str(pdf_path), options=pdfkit_opts, configuration=config)
            else:
                pdfkit.from_string(html_content, str(pdf_path), options=pdfkit_opts)
        except Exception as exc:
            logger.info("PDF export skipped: %s", exc)
            pdf_path = None

        report_meta = {
            "html_path": str(html_path),
            "json_path": str(json_path),
            "pdf_path": str(pdf_path) if pdf_path else None,
            "executive_summary": exec_summary,
            "generated_at": datetime.utcnow().isoformat(),
        }

        logger.info("ReportAgent completed for ticker=%s – html=%s", ticker, html_path)
        return {**payload, "report_meta": report_meta}

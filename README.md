# Sequential Task Agent – Investment Analyst 📈

> **An enterprise-grade AI investment analyst that executes 10 sequential reasoning tasks — exactly like a human financial analyst — powered by IBM Granite, IBM Langflow, and IBM Orchestrate.**

[![CI](https://github.com/your-org/investment-analyst-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/your-org/investment-analyst-agent/actions)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688.svg)](https://fastapi.tiangolo.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Architecture

```
User Query ("Should I invest in Apple?")
         │
         ▼
  React Frontend (Tailwind + Plotly)
         │
         ▼
  FastAPI Backend  ──────────────────► SQLite / PostgreSQL
         │                                    ▲
         ▼                                    │
  Pipeline Orchestrator (backend/pipeline.py) │
         │                                    │
         ├─► Step 1   DataCollectorAgent  ─────┤ yfinance, Finnhub, SEC EDGAR
         ├─► Step 2   DataValidationAgent ─────┤ Quality checks
         ├─► Step 3-4 FinancialRatioAgent ─────┤ KPIs + 20 ratios
         ├─► Step 5   CompetitorAgent     ─────┤ Parallel peer analysis
         ├─► Step 6   NewsAgent           ─────┤ NewsAPI, Marketaux
         ├─► Step 7   SentimentAgent      ─────┤ IBM Granite / VADER
         ├─► Step 8   RiskAgent           ─────┤ 8-dimension risk score
         ├─► Step 9   PredictionAgent     ─────┤ IBM Granite + TA
         ├─► Step 10  RecommendationAgent ─────┤ Strong Buy → Strong Sell
         └─► Step 11  ReportAgent         ─────┘ HTML + PDF + JSON
                │
                ▼
         IBM Langflow Workflow
         IBM Orchestrate Scheduler
         IBM watsonx.ai  (Granite 13B)
```

---

## Sequence Diagram

```
User        Frontend     Backend      Pipeline      Agents         Granite LLM
 │              │            │            │             │               │
 │ "Analyze     │            │            │             │               │
 │  AAPL"       │──POST /analyze──────────►             │               │
 │              │            │ run_pipeline()           │               │
 │              │            │────────────►  collect()──► yfinance      │
 │              │            │            │  validate() │               │
 │              │            │            │  ratios()   │               │
 │              │            │            │  peers()────► yfinance×5    │
 │              │            │            │  news()─────► NewsAPI       │
 │              │            │            │  sentiment()────────────────► Granite
 │              │            │            │  risk()     │               │
 │              │            │            │  predict()──────────────────► Granite
 │              │            │            │  recommend()────────────────► Granite
 │              │            │            │  report()   │               │
 │              │◄──── JSON payload ──────◄             │               │
 │◄── Dashboard │            │            │             │               │
```

---

## The 10-Step Sequential Pipeline

| Step | Agent | What it does |
|------|-------|-------------|
| 1 | **DataCollectorAgent** | Fetches OHLCV, income statement, balance sheet, cash flow, analyst ratings, SEC filings |
| 2 | **DataValidationAgent** | Checks missing fields, duplicates, currency mismatches, negative prices |
| 3–4 | **FinancialRatioAgent** | Extracts 15 KPIs, calculates 20+ ratios (current ratio → EV/EBITDA) |
| 5 | **CompetitorAgent** | Runs mini-pipelines for 4 peers in parallel; produces ranked comparison |
| 6 | **NewsAgent** | Fetches + deduplicates articles from NewsAPI & Marketaux |
| 7 | **SentimentAgent** | IBM Granite classifies each article; aggregates overall sentiment |
| 8 | **RiskAgent** | Scores 8 risk dimensions; weighted Overall Risk Score 0–100 |
| 9 | **PredictionAgent** | Short/medium/long-term outlooks + price targets via Granite & TA |
| 10 | **RecommendationAgent** | Strong Buy → Strong Sell with Granite reasoning + confidence |
| 11 | **ReportAgent** | Generates HTML/PDF/JSON report with embedded Plotly charts |

---

## Quick Start

### 1. Clone & configure

```bash
git clone https://github.com/your-org/investment-analyst-agent.git
cd investment-analyst-agent

# Create and populate .env
python setup_env.py
# Now edit .env and replace every CHANGE_ME_* value
```

### 2. Run with Docker Compose (recommended)

```bash
docker-compose up --build
```

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **Swagger UI**: http://localhost:8000/docs
- **IBM Langflow**: http://localhost:7860

### 3. Run locally (development)

```bash
# Backend
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
npm start
```

---

## Required API Keys

Fill these in `.env` (see `.env.example` for all options):

| Variable | Where to get it | Free tier? |
|----------|----------------|-----------|
| `IBM_WATSONX_API_KEY` | [IBM watsonx.ai](https://dataplatform.cloud.ibm.com) | Trial available |
| `IBM_WATSONX_PROJECT_ID` | watsonx.ai project settings | – |
| `ALPHA_VANTAGE_API_KEY` | [alphavantage.co](https://www.alphavantage.co/support/#api-key) | ✅ Free |
| `FINNHUB_API_KEY` | [finnhub.io](https://finnhub.io/dashboard) | ✅ Free |
| `NEWSAPI_KEY` | [newsapi.org](https://newsapi.org/account) | ✅ Free |
| `MARKETAUX_API_KEY` | [marketaux.com](https://www.marketaux.com/account/api) | ✅ Free |
| `POLYGON_API_KEY` | [polygon.io](https://polygon.io/dashboard) | ✅ Free |

> **yfinance** and **SEC EDGAR** require no API key.

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/analyze` | Run the full pipeline. Body: `{"ticker": "AAPL"}` |
| `GET` | `/dashboard/{ticker}` | Dashboard payload for the React frontend |
| `GET` | `/report/{ticker}?fmt=html` | Download HTML/PDF/JSON report |
| `GET` | `/history/{ticker}` | OHLCV price history |
| `GET` | `/news/{ticker}` | News articles + per-article sentiment |
| `GET` | `/recommendation/{ticker}` | Final recommendation |
| `GET` | `/ratios/{ticker}` | KPIs + all financial ratios |
| `GET` | `/comparison/{ticker}` | Competitor comparison table |
| `GET` | `/health` | Liveness check |

Full OpenAPI spec: http://localhost:8000/docs

### Example: Analyze Apple

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"ticker": "AAPL"}'
```

### Example response (truncated)

```json
{
  "ticker": "AAPL",
  "recommendation": {
    "recommendation": "Buy",
    "confidence": 0.72,
    "risk_level": "medium",
    "investment_horizon": "medium",
    "reasoning": "Apple demonstrates strong net margin of 25.3% and consistent..."
  },
  "risk_assessment": {
    "overall_risk_score": 42.5,
    "risk_level": "Medium",
    "dimensions": {
      "liquidity": {"score": 55.0, "note": "Current ratio=0.99, Quick ratio=0.85"},
      "debt": {"score": 60.0, "note": "D/E=1.79, Interest coverage=..."}
    }
  },
  "predictions": {
    "short_term": {"outlook": "bullish", "price_target": {"low": 178.0, "mid": 192.0, "high": 206.0}}
  }
}
```

---

## IBM Granite AI Prompts

Each Granite-powered agent uses a structured prompt:

**Sentiment Agent**
```
You are a financial sentiment analyst.
Classify the following news headline/summary for an investment context.
Respond with ONLY a JSON object with keys: sentiment, confidence, risk_score, key_events, explanation
TEXT: {article_text}
JSON:
```

**Recommendation Agent**
```
You are a senior investment analyst. Explain in 3–4 sentences why {ticker}
receives a '{recommendation}' recommendation.
Key data: Net Margin: {X}%, Revenue Growth: {Y}%, PE: {Z}, Risk: {level}
Explanation:
```

**Prediction Agent**
```
Based on the following financial summary, generate price predictions.
Respond with ONLY a JSON object with keys:
  short_term_outlook, medium_term_outlook, long_term_outlook,
  short_term_rationale, medium_term_rationale, long_term_rationale, confidence
COMPANY: {ticker}
SUMMARY: {financial_summary}
JSON:
```

---

## Folder Structure

```
Investment-Agent/
├── .env.example              ← Safe template (commit this)
├── .env                      ← Your secrets (git-ignored)
├── setup_env.py              ← Bootstrap helper
├── requirements.txt
├── pytest.ini
├── docker-compose.yml
│
├── backend/
│   ├── __init__.py
│   ├── config.py             ← Pydantic-Settings configuration
│   ├── database.py           ← Async SQLAlchemy engine + session
│   ├── main.py               ← FastAPI app + all REST endpoints
│   ├── pipeline.py           ← Sequential pipeline orchestrator
│   └── models/
│       ├── __init__.py
│       └── orm.py            ← Full relational database schema (11 tables)
│
├── agents/
│   ├── __init__.py
│   ├── data_collector.py     ← Step 1: yfinance + Finnhub + SEC EDGAR
│   ├── validator.py          ← Step 2: Data quality checks
│   ├── ratio_agent.py        ← Steps 3-4: KPI extraction + ratio calculation
│   ├── competitor_agent.py   ← Step 5: Parallel peer analysis
│   ├── news_agent.py         ← Step 6: NewsAPI + Marketaux
│   ├── sentiment_agent.py    ← Step 7: IBM Granite sentiment
│   ├── risk_agent.py         ← Step 8: 8-dimension risk scoring
│   ├── prediction_agent.py   ← Step 9: IBM Granite + technical analysis
│   ├── recommendation_agent.py ← Step 10: Final recommendation
│   └── report_agent.py       ← Step 11: HTML/PDF/JSON reports
│
├── workflows/
│   ├── langflow.json         ← IBM Langflow pipeline definition
│   └── orchestrate.yaml      ← IBM Orchestrate workflow + scheduling
│
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   └── src/
│       ├── App.js
│       ├── index.js / index.css
│       ├── api/client.js     ← Axios API client
│       ├── components/
│       │   ├── Layout.js     ← Nav + search bar
│       │   ├── Charts.js     ← Plotly charts (candlestick, radar, bar, sentiment)
│       │   └── Cards.js      ← Recommendation card, risk meter, KPI grid
│       └── pages/
│           ├── HomePage.js
│           ├── DashboardPage.js
│           ├── ComparisonPage.js
│           ├── NewsPage.js
│           └── ReportsPage.js
│
├── tests/
│   ├── __init__.py
│   ├── test_api.py           ← FastAPI integration tests (httpx AsyncClient)
│   └── test_agents.py        ← Unit tests for all 9 agents
│
├── docker/
│   └── Dockerfile.backend
│
├── .github/
│   └── workflows/
│       └── ci.yml            ← GitHub Actions CI/CD
│
└── reports/                  ← Generated HTML/PDF/JSON reports (git-ignored)
```

---

## Database Schema

| Table | Description |
|-------|-------------|
| `companies` | Company master data |
| `stock_prices` | OHLCV time series |
| `financial_statements` | Income / Balance / Cash flow |
| `ratios` | All computed financial ratios |
| `news_articles` | Raw news items |
| `sentiment_results` | Granite sentiment analysis output |
| `competitors` | Peer company mapping |
| `recommendations` | Final AI recommendations |
| `predictions` | Price outlook predictions |
| `reports` | Generated report metadata |
| `workflow_logs` | End-to-end pipeline execution logs |

---

## Running Tests

```bash
# All tests with coverage
pytest tests/ -v

# Agent unit tests only
pytest tests/test_agents.py -v

# API integration tests only
pytest tests/test_api.py -v

# With coverage HTML report
pytest tests/ --cov=agents --cov=backend --cov-report=html
open htmlcov/index.html
```

---

## IBM Langflow Setup

1. Start Langflow: `docker-compose up langflow`
2. Open http://localhost:7860
3. Import `workflows/langflow.json` via **File → Import**
4. Set IBM watsonx credentials in the Langflow environment or node settings
5. Run the flow with input `{"ticker": "AAPL"}`

---

## IBM Orchestrate Setup

1. Deploy to IBM Orchestrate following [IBM Docs](https://developer.ibm.com/components/ibm-robotic-process-automation/)
2. Upload `workflows/orchestrate.yaml` as a workflow definition
3. Set environment variables: `IBM_ORCHESTRATE_API_KEY`, `IBM_ORCHESTRATE_INSTANCE_ID`
4. Trigger via API or the schedule (weekdays 06:00 UTC by default)

---

## Validate .env

```bash
# Check for unfilled placeholders
python setup_env.py --check
```

---

## License

MIT License — see [LICENSE](LICENSE).

---

*Built with IBM watsonx.ai · Granite 13B · IBM Langflow · IBM Orchestrate · FastAPI · React · Plotly*

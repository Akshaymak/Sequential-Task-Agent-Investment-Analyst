Investment-Agent/
├── .env                      ← Your populated secrets  (git-ignored)
├── .env.example              ← Safe template to commit
├── .github/
│   └── workflows/
│       └── ci.yml            ← GitHub Actions CI/CD pipeline
├── README.md
├── docker-compose.yml
├── pytest.ini
├── requirements.txt
├── setup_env.py              ← Bootstrap: copies .env.example → .env
│
├── agents/
│   ├── __init__.py
│   ├── data_collector.py     ← Step 1 – yfinance, Finnhub, SEC EDGAR
│   ├── validator.py          ← Step 2 – Data quality & currency checks
│   ├── ratio_agent.py        ← Steps 3–4 – KPI extraction + ratio calc
│   ├── competitor_agent.py   ← Step 5 – Parallel peer benchmarking
│   ├── news_agent.py         ← Step 6 – NewsAPI + Marketaux fetch/dedup
│   ├── sentiment_agent.py    ← Step 7 – IBM Granite / VADER NLP
│   ├── risk_agent.py         ← Step 8 – 8-dimension risk scoring
│   ├── prediction_agent.py   ← Step 9 – Granite + technical analysis
│   ├── recommendation_agent.py ← Step 10 – Strong Buy → Strong Sell
│   └── report_agent.py       ← Step 11 – HTML/PDF/JSON reports
│
├── backend/
│   ├── __init__.py
│   ├── config.py             ← Pydantic-Settings (all env vars typed)
│   ├── database.py           ← Async SQLAlchemy engine + session factory
│   ├── main.py               ← FastAPI app + 8 REST endpoints
│   ├── pipeline.py           ← Sequential pipeline orchestrator
│   └── models/
│       ├── __init__.py
│       └── orm.py            ← 11-table relational schema (all ORM models)
│
├── docker/
│   └── Dockerfile.backend
│
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   └── src/
│       ├── App.js
│       ├── index.js
│       ├── index.css
│       ├── api/
│       │   └── client.js     ← Axios API client
│       ├── components/
│       │   ├── Charts.js     ← Plotly: candlestick, radar, bar, sentiment
│       │   ├── Cards.js      ← Recommendation card, risk meter, KPI grid
│       │   └── Layout.js     ← Nav bar + global search
│       └── pages/
│           ├── HomePage.js
│           ├── DashboardPage.js
│           ├── ComparisonPage.js
│           ├── NewsPage.js
│           └── ReportsPage.js
│
├── tests/
│   ├── __init__.py
│   ├── test_api.py           ← FastAPI integration tests
│   └── test_agents.py        ← Agent unit tests (no live API calls)
│
├── workflows/
│   ├── langflow.json         ← IBM Langflow flow definition (11 nodes)
│   └── orchestrate.yaml      ← IBM Orchestrate workflow + scheduling
│
└── reports/                  ← Generated HTML/PDF/JSON (git-ignored)

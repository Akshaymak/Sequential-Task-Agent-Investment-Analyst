"""
backend/models/orm.py
---------------------
All SQLAlchemy ORM models for the Investment Analyst database schema.

Tables
------
  companies            – Company master data
  stock_prices         – OHLCV time-series
  financial_statements – Income / Balance / Cash-flow data (annual + quarterly)
  ratios               – Computed financial ratios
  news_articles        – Raw news items
  sentiment_results    – Granite sentiment analysis output
  competitors          – Peer company mapping
  recommendations      – Final AI investment recommendations
  predictions          – Short / medium / long-term price predictions
  reports              – Generated report metadata
  workflow_logs        – End-to-end pipeline execution logs
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class RecommendationEnum(str, enum.Enum):
    STRONG_BUY = "Strong Buy"
    BUY = "Buy"
    ACCUMULATE = "Accumulate"
    HOLD = "Hold"
    REDUCE = "Reduce"
    SELL = "Sell"
    STRONG_SELL = "Strong Sell"


class SentimentEnum(str, enum.Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class StatementTypeEnum(str, enum.Enum):
    INCOME = "income"
    BALANCE = "balance"
    CASHFLOW = "cashflow"


class PeriodTypeEnum(str, enum.Enum):
    ANNUAL = "annual"
    QUARTERLY = "quarterly"


class WorkflowStatusEnum(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------

class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sector: Mapped[Optional[str]] = mapped_column(String(120))
    industry: Mapped[Optional[str]] = mapped_column(String(120))
    country: Mapped[Optional[str]] = mapped_column(String(80))
    exchange: Mapped[Optional[str]] = mapped_column(String(20))
    currency: Mapped[Optional[str]] = mapped_column(String(10))
    market_cap: Mapped[Optional[float]] = mapped_column(Float)
    employees: Mapped[Optional[int]] = mapped_column(Integer)
    website: Mapped[Optional[str]] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(Text)
    logo_url: Mapped[Optional[str]] = mapped_column(String(512))
    ipo_date: Mapped[Optional[datetime]] = mapped_column(DateTime)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=func.now(), onupdate=func.now())

    # relationships
    prices: Mapped[list["StockPrice"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    statements: Mapped[list["FinancialStatement"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    ratios: Mapped[list["FinancialRatio"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    news: Mapped[list["NewsArticle"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    sentiments: Mapped[list["SentimentResult"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    recommendations: Mapped[list["Recommendation"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    reports: Mapped[list["Report"]] = relationship(back_populates="company", cascade="all, delete-orphan")


# ---------------------------------------------------------------------------
# Stock Prices
# ---------------------------------------------------------------------------

class StockPrice(Base):
    __tablename__ = "stock_prices"
    __table_args__ = (
        UniqueConstraint("company_id", "date", "interval", name="uq_price_company_date_interval"),
        Index("ix_stock_prices_ticker_date", "company_id", "date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    interval: Mapped[str] = mapped_column(String(10), default="1d")   # 1m, 5m, 1h, 1d, 1wk, 1mo
    open: Mapped[Optional[float]] = mapped_column(Float)
    high: Mapped[Optional[float]] = mapped_column(Float)
    low: Mapped[Optional[float]] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    adj_close: Mapped[Optional[float]] = mapped_column(Float)
    volume: Mapped[Optional[int]] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(40), default="yfinance")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    company: Mapped["Company"] = relationship(back_populates="prices")


# ---------------------------------------------------------------------------
# Financial Statements
# ---------------------------------------------------------------------------

class FinancialStatement(Base):
    __tablename__ = "financial_statements"
    __table_args__ = (
        UniqueConstraint("company_id", "statement_type", "period_type", "period_date", name="uq_statement"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    statement_type: Mapped[StatementTypeEnum] = mapped_column(Enum(StatementTypeEnum), nullable=False)
    period_type: Mapped[PeriodTypeEnum] = mapped_column(Enum(PeriodTypeEnum), default=PeriodTypeEnum.ANNUAL)
    period_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    data: Mapped[dict] = mapped_column(JSON, nullable=False)   # Raw key→value financials
    source: Mapped[str] = mapped_column(String(40), default="yfinance")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=func.now(), onupdate=func.now())

    company: Mapped["Company"] = relationship(back_populates="statements")


# ---------------------------------------------------------------------------
# Financial Ratios
# ---------------------------------------------------------------------------

class FinancialRatio(Base):
    __tablename__ = "ratios"
    __table_args__ = (
        UniqueConstraint("company_id", "period_date", name="uq_ratio_company_period"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    period_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Liquidity
    current_ratio: Mapped[Optional[float]] = mapped_column(Float)
    quick_ratio: Mapped[Optional[float]] = mapped_column(Float)

    # Leverage
    debt_equity_ratio: Mapped[Optional[float]] = mapped_column(Float)
    interest_coverage: Mapped[Optional[float]] = mapped_column(Float)

    # Profitability
    gross_margin: Mapped[Optional[float]] = mapped_column(Float)
    operating_margin: Mapped[Optional[float]] = mapped_column(Float)
    net_margin: Mapped[Optional[float]] = mapped_column(Float)
    roe: Mapped[Optional[float]] = mapped_column(Float)
    roa: Mapped[Optional[float]] = mapped_column(Float)
    free_cash_flow_margin: Mapped[Optional[float]] = mapped_column(Float)

    # Valuation
    pe_ratio: Mapped[Optional[float]] = mapped_column(Float)
    pb_ratio: Mapped[Optional[float]] = mapped_column(Float)
    ps_ratio: Mapped[Optional[float]] = mapped_column(Float)
    peg_ratio: Mapped[Optional[float]] = mapped_column(Float)
    ev_ebitda: Mapped[Optional[float]] = mapped_column(Float)

    # Growth
    revenue_growth_yoy: Mapped[Optional[float]] = mapped_column(Float)
    eps_growth_yoy: Mapped[Optional[float]] = mapped_column(Float)

    # Dividend
    dividend_yield: Mapped[Optional[float]] = mapped_column(Float)
    payout_ratio: Mapped[Optional[float]] = mapped_column(Float)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    company: Mapped["Company"] = relationship(back_populates="ratios")


# ---------------------------------------------------------------------------
# News Articles
# ---------------------------------------------------------------------------

class NewsArticle(Base):
    __tablename__ = "news_articles"
    __table_args__ = (
        Index("ix_news_company_published", "company_id", "published_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    external_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    url: Mapped[Optional[str]] = mapped_column(String(1024))
    source: Mapped[Optional[str]] = mapped_column(String(120))
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    relevance_score: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    company: Mapped["Company"] = relationship(back_populates="news")
    sentiment: Mapped[Optional["SentimentResult"]] = relationship(back_populates="article", uselist=False)


# ---------------------------------------------------------------------------
# Sentiment Results
# ---------------------------------------------------------------------------

class SentimentResult(Base):
    __tablename__ = "sentiment_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    article_id: Mapped[Optional[int]] = mapped_column(ForeignKey("news_articles.id", ondelete="SET NULL"))
    sentiment: Mapped[SentimentEnum] = mapped_column(Enum(SentimentEnum), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    risk_score: Mapped[Optional[float]] = mapped_column(Float)
    key_events: Mapped[Optional[list]] = mapped_column(JSON)   # ["earnings miss", "product launch"]
    explanation: Mapped[Optional[str]] = mapped_column(Text)
    model_used: Mapped[str] = mapped_column(String(80), default="granite")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    company: Mapped["Company"] = relationship(back_populates="sentiments")
    article: Mapped[Optional["NewsArticle"]] = relationship(back_populates="sentiment")


# ---------------------------------------------------------------------------
# Competitors
# ---------------------------------------------------------------------------

class Competitor(Base):
    __tablename__ = "competitors"
    __table_args__ = (
        UniqueConstraint("company_id", "competitor_id", name="uq_competitor_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    competitor_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    similarity_score: Mapped[Optional[float]] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(40), default="manual")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())


# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------

class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    recommendation: Mapped[RecommendationEnum] = mapped_column(Enum(RecommendationEnum), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)       # 0.0 – 1.0
    risk_level: Mapped[str] = mapped_column(String(20), default="medium")  # low | medium | high | very_high
    investment_horizon: Mapped[str] = mapped_column(String(20), default="medium")  # short | medium | long
    reasoning: Mapped[Optional[str]] = mapped_column(Text)
    supporting_evidence: Mapped[Optional[dict]] = mapped_column(JSON)
    risk_score: Mapped[Optional[float]] = mapped_column(Float)
    model_used: Mapped[str] = mapped_column(String(80), default="granite")
    workflow_run_id: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    company: Mapped["Company"] = relationship(back_populates="recommendations")


# ---------------------------------------------------------------------------
# Predictions
# ---------------------------------------------------------------------------

class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    horizon: Mapped[str] = mapped_column(String(20), nullable=False)   # short | medium | long
    outlook: Mapped[str] = mapped_column(String(20), nullable=False)   # bullish | bearish | neutral
    price_target_low: Mapped[Optional[float]] = mapped_column(Float)
    price_target_mid: Mapped[Optional[float]] = mapped_column(Float)
    price_target_high: Mapped[Optional[float]] = mapped_column(Float)
    rationale: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[Optional[float]] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    company: Mapped["Company"] = relationship(back_populates="predictions")


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    report_type: Mapped[str] = mapped_column(String(40), default="full")   # full | summary | news
    format: Mapped[str] = mapped_column(String(10), default="html")        # html | pdf | json
    file_path: Mapped[Optional[str]] = mapped_column(String(512))
    file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer)
    workflow_run_id: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

    company: Mapped["Company"] = relationship(back_populates="reports")


# ---------------------------------------------------------------------------
# Workflow Logs
# ---------------------------------------------------------------------------

class WorkflowLog(Base):
    __tablename__ = "workflow_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    step_name: Mapped[str] = mapped_column(String(80), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[WorkflowStatusEnum] = mapped_column(
        Enum(WorkflowStatusEnum), default=WorkflowStatusEnum.PENDING
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer)
    input_data: Mapped[Optional[dict]] = mapped_column(JSON)
    output_data: Mapped[Optional[dict]] = mapped_column(JSON)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=func.now())

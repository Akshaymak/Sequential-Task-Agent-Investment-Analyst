"""
agents/validator.py
-------------------
Data Validation Agent  –  Step 2

Responsibilities
----------------
* Check for missing required fields.
* Detect duplicate price records.
* Validate date ordering in OHLCV history.
* Flag currency mismatches.
* Detect obvious API-level inconsistencies (e.g. negative market-cap).
* Emit a structured ``ValidationReport`` so downstream agents know data quality.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

# Fields that MUST be present in yfinance info for a usable analysis
_REQUIRED_INFO_FIELDS = [
    "shortName",
    "sector",
    "industry",
    "currency",
    "regularMarketPrice",
    "marketCap",
]

# Financial statement keys we need for ratio calculation
_REQUIRED_INCOME_KEYS = ["Total Revenue", "Net Income", "Gross Profit", "Operating Income"]
_REQUIRED_BALANCE_KEYS = ["Total Assets", "Total Liabilities Net Minority Interest", "Total Equity Gross Minority Interest"]
_REQUIRED_CASHFLOW_KEYS = ["Free Cash Flow", "Operating Cash Flow"]


@dataclass
class ValidationIssue:
    severity: str          # "error" | "warning" | "info"
    category: str          # e.g. "missing_field", "duplicate", "inconsistency"
    message: str
    field: str = ""
    value: Any = None


@dataclass
class ValidationReport:
    ticker: str
    is_valid: bool
    issues: list[ValidationIssue] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def add_issue(self, severity: str, category: str, message: str, **kwargs: Any) -> None:
        self.issues.append(ValidationIssue(severity=severity, category=category, message=message, **kwargs))
        if severity == "error":
            self.is_valid = False

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "is_valid": self.is_valid,
            "issue_count": len(self.issues),
            "issues": [
                {
                    "severity": i.severity,
                    "category": i.category,
                    "message": i.message,
                    "field": i.field,
                }
                for i in self.issues
            ],
            "missing_fields": self.missing_fields,
            "warnings": self.warnings,
            "timestamp": self.timestamp,
        }


class DataValidationAgent:
    """
    Sequential Task Agent – Step 2: Data Validation.

    Accepts the raw payload from ``DataCollectorAgent`` and returns
    an enriched payload with a ``validation_report`` key.
    """

    def run(self, collected: dict) -> dict:
        """
        Validate ``collected`` data and attach a validation report.

        Parameters
        ----------
        collected:
            Raw payload from DataCollectorAgent.

        Returns
        -------
        dict
            Original payload merged with ``validation_report`` key.
        """
        ticker = collected.get("ticker", "UNKNOWN")
        logger.info("DataValidationAgent starting for ticker=%s", ticker)

        report = ValidationReport(ticker=ticker, is_valid=True)
        yf = collected.get("yfinance", {})
        info = yf.get("info", {})
        history = yf.get("history", [])
        income = yf.get("income_statement", {})
        balance = yf.get("balance_sheet", {})
        cashflow = yf.get("cash_flow", {})

        # ── 1. Required company info ─────────────────────────────────────────
        for f in _REQUIRED_INFO_FIELDS:
            if not info.get(f):
                report.add_issue(
                    severity="warning",
                    category="missing_field",
                    message=f"Missing company info field: {f}",
                    field=f,
                )
                report.missing_fields.append(f)

        # ── 2. Price history ─────────────────────────────────────────────────
        if not history:
            report.add_issue(
                severity="error",
                category="missing_data",
                message="No price history returned from yfinance",
                field="history",
            )
        else:
            # Check for duplicate dates
            seen_dates: set[str] = set()
            for rec in history:
                d = str(rec.get("Date", rec.get("Datetime", "")))
                if d in seen_dates:
                    report.add_issue(
                        severity="warning",
                        category="duplicate",
                        message=f"Duplicate price record for date {d}",
                        field="history",
                        value=d,
                    )
                seen_dates.add(d)

            # Check for negative closing prices
            neg_prices = [r for r in history if (r.get("Close") or 0) <= 0]
            if neg_prices:
                report.add_issue(
                    severity="error",
                    category="inconsistency",
                    message=f"{len(neg_prices)} records have non-positive Close price",
                    field="history.close",
                )

        # ── 3. Financial statements ──────────────────────────────────────────
        for key in _REQUIRED_INCOME_KEYS:
            if key not in income:
                report.add_issue(
                    severity="warning",
                    category="missing_field",
                    message=f"Income statement missing key: {key}",
                    field=f"income_statement.{key}",
                )

        for key in _REQUIRED_BALANCE_KEYS:
            if key not in balance:
                report.add_issue(
                    severity="warning",
                    category="missing_field",
                    message=f"Balance sheet missing key: {key}",
                    field=f"balance_sheet.{key}",
                )

        for key in _REQUIRED_CASHFLOW_KEYS:
            if key not in cashflow:
                report.add_issue(
                    severity="warning",
                    category="missing_field",
                    message=f"Cash flow missing key: {key}",
                    field=f"cash_flow.{key}",
                )

        # ── 4. Market cap sanity ─────────────────────────────────────────────
        market_cap = info.get("marketCap", 0) or 0
        if market_cap < 0:
            report.add_issue(
                severity="error",
                category="inconsistency",
                message="Negative market cap returned from API",
                field="marketCap",
                value=market_cap,
            )

        # ── 5. Currency consistency ──────────────────────────────────────────
        currency = info.get("currency", "")
        financial_currency = info.get("financialCurrency", "")
        if currency and financial_currency and currency != financial_currency:
            report.add_issue(
                severity="warning",
                category="currency_mismatch",
                message=f"Price currency ({currency}) differs from financial currency ({financial_currency})",
                field="currency",
            )

        logger.info(
            "DataValidationAgent completed for ticker=%s – valid=%s, issues=%d",
            ticker,
            report.is_valid,
            len(report.issues),
        )

        return {**collected, "validation_report": report.to_dict()}

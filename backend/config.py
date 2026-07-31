"""
backend/config.py
-----------------
Centralised application configuration loaded from environment variables / .env file.
All settings are typed with Pydantic-Settings for validation at startup.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    app_name: str = "Investment Analyst Agent"
    app_env: str = "development"
    app_port: int = 8000
    app_host: str = "0.0.0.0"
    app_debug: bool = True
    app_version: str = "1.0.0"
    secret_key: str = "CHANGE_ME"
    allowed_origins: str = "http://localhost:3000,http://localhost:5173"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    # ── JWT ───────────────────────────────────────────────────────────────────
    jwt_secret_key: str = "CHANGE_ME"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 7

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./investment_agent.db"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "investment_agent"
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"

    # ── Redis ─────────────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"
    redis_password: str = ""

    # ── IBM watsonx / Granite ─────────────────────────────────────────────────
    ibm_watsonx_api_key: str = ""
    ibm_watsonx_project_id: str = ""
    ibm_watsonx_url: str = "https://us-south.ml.cloud.ibm.com"
    ibm_granite_model_id: str = "ibm/granite-13b-instruct-v2"
    ibm_granite_max_tokens: int = 4096
    ibm_granite_temperature: float = 0.1
    ibm_granite_top_p: float = 0.9

    # ── IBM Langflow ──────────────────────────────────────────────────────────
    ibm_langflow_api_url: str = "http://localhost:7860"
    ibm_langflow_api_key: str = ""
    ibm_langflow_flow_id: str = ""

    # ── IBM Orchestrate ───────────────────────────────────────────────────────
    ibm_orchestrate_api_url: str = "https://api.orchestrate.ibm.com"
    ibm_orchestrate_api_key: str = ""
    ibm_orchestrate_instance_id: str = ""
    ibm_orchestrate_space_id: str = ""

    # ── IBM COS ───────────────────────────────────────────────────────────────
    ibm_cos_api_key: str = ""
    ibm_cos_instance_id: str = ""
    ibm_cos_bucket: str = "investment-analyst-reports"
    ibm_cos_endpoint: str = "https://s3.us-south.cloud-object-storage.appdomain.cloud"

    # ── Financial Data APIs ───────────────────────────────────────────────────
    yahoo_finance_enabled: bool = True

    alpha_vantage_api_key: str = ""
    alpha_vantage_base_url: str = "https://www.alphavantage.co/query"

    polygon_api_key: str = ""
    polygon_base_url: str = "https://api.polygon.io/v2"

    finnhub_api_key: str = ""
    finnhub_base_url: str = "https://finnhub.io/api/v1"

    sec_edgar_base_url: str = "https://data.sec.gov"
    sec_edgar_user_agent: str = "InvestmentAgent/1.0 contact@example.com"

    # ── News APIs ─────────────────────────────────────────────────────────────
    newsapi_key: str = ""
    newsapi_base_url: str = "https://newsapi.org/v2"

    marketaux_api_key: str = ""
    marketaux_base_url: str = "https://api.marketaux.com/v1"

    benzinga_api_key: str = ""

    # ── Email ─────────────────────────────────────────────────────────────────
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@investmentagent.ai"
    smtp_tls: bool = True

    # ── Logging ───────────────────────────────────────────────────────────────
    log_level: str = "INFO"
    log_format: str = "json"
    log_file: str = "logs/app.log"
    log_rotation: str = "10 MB"
    log_retention: str = "30 days"

    sentry_dsn: str = ""
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_service_name: str = "investment-analyst-agent"

    # ── Rate Limiting ─────────────────────────────────────────────────────────
    rate_limit_requests_per_minute: int = 60
    rate_limit_burst: int = 20

    # ── Reports ───────────────────────────────────────────────────────────────
    reports_dir: str = "./reports"
    wkhtmltopdf_path: str = "/usr/bin/wkhtmltopdf"

    # ── Celery ────────────────────────────────────────────────────────────────
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_always_eager: bool = False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton Settings instance."""
    return Settings()

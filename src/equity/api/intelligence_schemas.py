from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, Field


class SnapshotQuery(BaseModel):
    symbol: str | None = Field(default=None, max_length=16, pattern=r"^[A-Z][A-Z0-9.\-]*$")
    as_of: AwareDatetime | None = None
    offset: int = Field(default=0, ge=0, le=500000)
    limit: int = Field(default=50, ge=1, le=200)
    snapshot_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    horizon_sessions: int | None = Field(default=None, ge=1, le=252)
    metric: str | None = Field(default=None, max_length=100)
    series: str | None = Field(default=None, max_length=32)
    event_type: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=32)
    start: date | None = None
    end: date | None = None
    sort_by: str | None = Field(default=None, max_length=50)
    direction: Literal["asc", "desc"] = "desc"


class SnapshotPage[T](BaseModel):
    data: list[T]
    snapshot_id: str
    as_of: AwareDatetime
    next_offset: int | None
    coverage: str
    freshness: FreshnessOut | None = None
    availability: str = "available"


class StatementOut(BaseModel):
    symbol: str
    company_id: str
    metric: str
    taxonomy: str
    concept: str
    unit: str
    currency: str | None
    original_value: str
    period_start: date | None
    period_end: date
    period_kind: str
    fiscal_year_reported: int | None
    fiscal_period_reported: str | None
    filed: date
    accepted_at: AwareDatetime | None
    available_at: AwareDatetime
    observed_at: AwareDatetime
    availability_proxy: bool
    accession: str
    form: str
    source_url: str
    revision_status: str


class FinancialIndicatorsOut(BaseModel):
    symbol: str
    available_at: AwareDatetime
    financial_period_end: date
    revenue_yoy: float | None
    net_income_yoy: float | None
    eps_yoy: float | None
    gross_margin: float | None
    operating_margin: float | None
    profit_margin: float | None
    quarter_roa: float | None
    quarter_roe: float | None
    liabilities_assets: float | None
    debt_equity: float | None
    current_ratio: float | None
    interest_coverage: float | None
    free_cash_flow: str | None


class MacroOut(BaseModel):
    series: str
    available_at: AwareDatetime
    period: date
    value: float | None
    yoy: float | None
    availability_proxy: bool


class NewsIntelligenceOut(BaseModel):
    symbol: str
    published_at: AwareDatetime
    available_at: AwareDatetime
    observed_at: AwareDatetime
    headline: str
    source_url: str | None
    url: str | None = None
    article_id: str
    positive: float
    negative: float
    neutral: float
    sentiment: float
    sentiment_revision: str
    sentiment_vintage_verified: bool
    intelligence_cluster_id: str
    near_duplicate: bool
    associated_companies: list[str]
    source_category: str
    relevance_basis: str
    verification: str
    event_candidates_v2: str = Field(
        description="JSON list of unverified lexical event candidates; no materiality probability"
    )


class CorporateEventOut(BaseModel):
    event_id: str
    symbol: str
    company_id: str
    event_type: str
    description: str
    event_at: AwareDatetime | None
    first_publicly_known_at: AwareDatetime
    first_known_basis: str
    detected_at: AwareDatetime
    source_url: str
    accession: str
    source_reliability: str
    verification: str
    semantic_verification: str
    sentiment: float | None
    severity: float | None
    impact_horizon: int | None
    model_version: str
    supporting_evidence: str
    related_articles: list[str]


class FinancialForecastOut(BaseModel):
    symbol: str
    metric: str
    forecast_fiscal_index: int
    first_release_at: AwareDatetime
    cutoff_at: AwareDatetime
    prediction: str
    lower_bound: str
    upper_bound: str
    model_id: str
    approved: bool
    action: str
    horizon: str


class ReturnForecastOut(BaseModel):
    symbol: str
    horizon_sessions: int
    generated_at: AwareDatetime
    available_at: AwareDatetime
    model_id: str
    feature_snapshot: str
    expected_return: float
    expected_excess_return: float
    probability_positive: float
    probability_outperform: float
    probability_downside: float
    lower_return: float
    upper_return: float
    approved: bool
    action: str
    freshness: str
    limitation: str


class ProfileOut(BaseModel):
    symbol: str
    name: str
    exchange: str | None
    currency: str | None
    industry: str | None
    observed_at: datetime
    source: str
    historical_classification: bool


class ValuationMetricOut(BaseModel):
    symbol: str
    metric: str
    value: str | None
    unit: str
    status: str
    reason: str
    available_at: AwareDatetime
    observed_at: AwareDatetime
    source: str
    source_field: str | None
    source_sha256: str
    bank_policy: bool
    historical_point_in_time: bool
    approved: bool


class FreshnessOut(BaseModel):
    source_created_at: AwareDatetime
    newest_known_available_at: AwareDatetime | None
    source_age_seconds: float
    interpretation: str = "Source age is not a universal economic-data expiry threshold"


class ForecastAvailabilityOut(BaseModel):
    symbol: str
    horizon_sessions: int
    status: Literal["available", "unavailable", "failed"]
    available_at: AwareDatetime
    generated_at: AwareDatetime
    model_id: str
    feature_snapshot: str
    artifact_sha256: str
    input_coverage: str
    missing_inputs: list[str]
    reason: str
    approved: Literal[False]
    action: Literal["WAIT"]
    entry_session: date | None = None
    exit_session: date | None = None
    expected_return: float | None = None
    expected_excess_return: float | None = None
    probability_positive: float | None = None
    probability_outperform: float | None = None
    probability_downside: float | None = None
    expected_volatility: float | None = None
    expected_drawdown: float | None = None
    lower_return: float | None = None
    upper_return: float | None = None
    lower_volatility: float | None = None
    upper_volatility: float | None = None
    lower_drawdown: float | None = None
    upper_drawdown: float | None = None
    drift_flags: list[dict[str, str]] = []


class DatabasePage[T](BaseModel):
    data: list[T]
    as_of: AwareDatetime
    next_offset: int | None
    sequence_watermark: int | None = None


class ShadowOut(BaseModel):
    id: str
    batch_id: str
    symbol: str
    horizon: int
    generated_at: AwareDatetime
    entry_session: date | None
    exit_session: date | None
    status: Literal["available", "unavailable", "failed"]
    record: dict[str, Any]


class ShadowWrite(BaseModel):
    batch_id: str = Field(
        pattern=r"^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$"
    )


class NarrativeEventOut(BaseModel):
    candidate_id: str
    symbol: str
    event_type: str
    stage: str
    source_url: str
    source_sha256: str
    evidence_start: int
    evidence_end: int
    evidence_excerpt: str
    uncertain_language: bool
    verification: str
    narrative_human_reviewed: bool
    severity: float | None
    model_version: str
    available_at: AwareDatetime
    observed_at: AwareDatetime


class ModelPerformanceOut(BaseModel):
    model_id: str
    family: str
    task: str | None
    horizon_sessions: int | None
    approved: bool
    validation_status: str
    features: list[str]
    metrics: dict[str, Any]
    source_versions: dict[str, Any]

"""SQLAlchemy database models."""

from datetime import datetime, timezone
import os
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Index,
    JSON,
    BigInteger,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()
MARKETDATA_SCHEMA = os.getenv("DATABASE_MARKETDATA_SCHEMA", "capital_mechanics")


class Scan(Base):
    """Represents a screening run."""

    __tablename__ = "scans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    scan_type = Column(String(50), nullable=False)  # regular, premarket, afterhours
    parameters = Column(Text)  # JSON string of scan parameters
    total_screened = Column(Integer, nullable=False, default=0)
    total_candidates = Column(Integer, nullable=False, default=0)
    duration_seconds = Column(Float)
    
    # Relationships
    candidates = relationship("Candidate", back_populates="scan", cascade="all, delete-orphan")
    symbol_analyses = relationship("SymbolAnalysis", back_populates="scan", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Scan(id={self.id}, timestamp={self.timestamp}, candidates={self.total_candidates})>"


class Candidate(Base):
    """Represents a stock that passed screening criteria."""

    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scan_id = Column(Integer, ForeignKey("scans.id"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    
    # Price and volume
    price = Column(Float, nullable=False)
    volume = Column(Integer, nullable=False)
    volume_avg_30d = Column(Integer)
    vol_x_avg = Column(Float)  # Volume multiplier
    
    # Technical indicators
    rsi = Column(Float)
    atr_compression_score = Column(Float)
    
    # Float analysis
    float_millions = Column(Float)
    shares_outstanding_millions = Column(Float)
    float_rotation_potential = Column(Float)
    
    # Market data
    market_cap = Column(Float)
    bid = Column(Float)
    ask = Column(Float)
    spread_pct = Column(Float)
    liquidity_score = Column(Float)  # 0-100 liquidity quality score
    
    # Risk flags
    dilution_risk = Column(Boolean, default=False)
    recent_sec_forms = Column(String(200))  # Comma-separated form types
    
    # Accumulation phase analysis
    accumulation_phase = Column(String(50))  # early_accumulation, base_building, panic_phase, unknown
    accumulation_confidence = Column(Float)  # 0.0 to 1.0
    accumulation_conditions_met = Column(Integer)  # Number of conditions met (0-6)
    accumulation_full_data = Column(Text)  # Full accumulation result with all metrics and conditions (JSON as text)
    
    # Dilution watch analysis
    dilution_watch_flagged = Column(Boolean, default=False)  # Premium > threshold
    offering_price = Column(Float, nullable=True)  # Last offering price
    premium_pct = Column(Float, nullable=True)  # Premium percentage
    offering_form = Column(String(10), nullable=True)  # S-1, S-3, 424B5, etc.
    offering_date = Column(String(20), nullable=True)  # Filing date
    offering_agent = Column(String(200), nullable=True)  # Placement agent
    dilution_confidence = Column(Float, nullable=True)  # 0.0-1.0
    dilution_snippet = Column(Text, nullable=True)  # Extracted text
    
    # Reverse split awareness
    reverse_split_count_365d = Column(Integer, nullable=True)
    shareholder_value_destruction_factor = Column(Float, nullable=True)
    shareholder_value_destruction_multiple = Column(Float, nullable=True)
    
    # Breakout setup analysis
    breakout_score = Column(Float, nullable=True)  # 0-100 breakout setup score
    is_high_conviction = Column(Boolean, default=False)  # High conviction breakout setup
    range_tightness = Column(Float, nullable=True)  # 5-day range as % of price
    ma_distance_50 = Column(Float, nullable=True)  # Distance from 50MA as %
    breakout_setup_data = Column(Text, nullable=True)  # Full breakout setup JSON
    
    # Additional metadata
    exchange = Column(String(20))
    industry = Column(String(100))
    category = Column(String(100))
    notes = Column(Text)
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    scan = relationship("Scan", back_populates="candidates")

    # Indexes for common queries
    __table_args__ = (
        Index("idx_candidate_ticker_scan", "ticker", "scan_id"),
        Index("idx_candidate_dilution", "dilution_risk"),
        Index("idx_candidate_vol_x_avg", "vol_x_avg"),
        Index("idx_candidate_dilution_watch", "dilution_watch_flagged"),
    )

    def __repr__(self) -> str:
        return f"<Candidate(ticker={self.ticker}, price={self.price}, vol_x_avg={self.vol_x_avg})>"


class SymbolAnalysis(Base):
    """
    Comprehensive analysis tracking for every symbol screened.
    
    Tracks all calculations, filter decisions, and rejection reasons.
    This allows full transparency into why symbols passed or failed.
    """

    __tablename__ = "symbol_analyses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scan_id = Column(Integer, ForeignKey("scans.id"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False, index=True)
    
    # Final outcome
    passed = Column(Boolean, nullable=False, index=True)  # True if passed all filters
    rejection_reason = Column(String(200), nullable=True)  # Why it was rejected (which filter)
    
    # Price data
    price = Column(Float, nullable=True)
    bid = Column(Float, nullable=True)
    ask = Column(Float, nullable=True)
    spread_pct = Column(Float, nullable=True)
    
    # Volume metrics
    volume = Column(Integer, nullable=True)
    volume_avg = Column(Integer, nullable=True)
    vol_x_avg = Column(Float, nullable=True)
    
    # Technical indicators
    rsi = Column(Float, nullable=True)
    atr_compression_score = Column(Float, nullable=True)
    
    # Drawdown analysis
    drawdown_pct = Column(Float, nullable=True)  # Peak-to-trough drawdown
    peak_to_current_pct = Column(Float, nullable=True)  # Peak-to-current drawdown
    high_period = Column(Float, nullable=True)  # High price in lookback period
    low_period = Column(Float, nullable=True)  # Low price in lookback period
    drawdown_lookback_days = Column(Integer, nullable=True)
    
    # Float analysis
    float_millions = Column(Float, nullable=True)
    shares_outstanding_millions = Column(Float, nullable=True)
    float_rotation = Column(Float, nullable=True)
    
    # Liquidity analysis
    liquidity_score = Column(Float, nullable=True)
    liquidity_metrics = Column(Text, nullable=True)  # JSON string with detailed metrics
    
    # Filter results (which filters passed/failed)
    filter_results = Column(Text, nullable=True)  # JSON string: {"filter_1": {"passed": true, "reason": "..."}, ...}
    
    # Accumulation analysis (full details)
    accumulation_phase = Column(String(50), nullable=True)
    accumulation_confidence = Column(Float, nullable=True)
    accumulation_conditions_met = Column(Integer, nullable=True)
    accumulation_full_data = Column(Text, nullable=True)  # JSON string with all accumulation metrics
    
    # Dilution analysis (full details)
    dilution_risk = Column(Boolean, nullable=True)
    dilution_keywords = Column(String(500), nullable=True)
    dilution_watch_flagged = Column(Boolean, nullable=True)
    offering_price = Column(Float, nullable=True)
    premium_pct = Column(Float, nullable=True)
    offering_form = Column(String(10), nullable=True)
    offering_date = Column(String(20), nullable=True)
    offering_agent = Column(String(200), nullable=True)
    dilution_confidence = Column(Float, nullable=True)
    dilution_snippet = Column(Text, nullable=True)
    dilution_full_data = Column(Text, nullable=True)  # JSON string with all dilution details
    
    # Reverse split tracking
    reverse_split_count_365d = Column(Integer, nullable=True)
    shareholder_value_destruction_factor = Column(Float, nullable=True)
    shareholder_value_destruction_multiple = Column(Float, nullable=True)
    
    # Error tracking
    error_occurred = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    scan = relationship("Scan", back_populates="symbol_analyses")
    
    # Indexes
    __table_args__ = (
        Index("idx_symbol_analysis_ticker_scan", "ticker", "scan_id"),
        Index("idx_symbol_analysis_passed", "passed"),
        Index("idx_symbol_analysis_rejection", "rejection_reason"),
    )

    def __repr__(self) -> str:
        status = "PASSED" if self.passed else f"REJECTED: {self.rejection_reason}"
        return f"<SymbolAnalysis(ticker={self.ticker}, {status})>"


class OHLCVCache(Base):
    """Cache for historical OHLCV data to reduce API calls."""

    __tablename__ = "ohlcv_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, index=True)
    date = Column(DateTime, nullable=False, index=True)
    
    # OHLCV data
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(Integer, nullable=False)
    
    # Metadata
    fetched_at = Column(DateTime, default=datetime.utcnow)
    
    # Composite index for ticker + date queries
    __table_args__ = (
        Index("idx_ohlcv_ticker_date", "ticker", "date"),
    )

    def __repr__(self) -> str:
        return f"<OHLCVCache(ticker={self.ticker}, date={self.date}, close={self.close})>"


class SECFiling(Base):
    """SEC filing records for tracking dilution risk."""

    __tablename__ = "sec_filings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, index=True)
    cik = Column(String(10), nullable=False, index=True)
    
    # Filing details
    form_type = Column(String(20), nullable=False)
    filing_date = Column(DateTime, nullable=False, index=True)
    accession_number = Column(String(50), unique=True)
    
    # Document details
    primary_document = Column(String(200))
    primary_doc_description = Column(Text)
    
    # Risk flags
    contains_dilution_keywords = Column(Boolean, default=False)
    keywords_found = Column(String(500))  # Comma-separated keywords
    
    # Metadata
    fetched_at = Column(DateTime, default=datetime.utcnow)
    
    # Indexes
    __table_args__ = (
        Index("idx_filing_ticker_date", "ticker", "filing_date"),
        Index("idx_filing_dilution", "contains_dilution_keywords"),
    )

    def __repr__(self) -> str:
        return f"<SECFiling(ticker={self.ticker}, form={self.form_type}, date={self.filing_date})>"


class ExcludedStock(Base):
    """Stocks excluded from screening."""
    
    __tablename__ = "excluded_stocks"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, unique=True, index=True)
    scanned_date = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    excluded_data = Column(Text, nullable=True)  # JSON string with additional context (price, reason, etc.)
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    __table_args__ = (
        Index("idx_excluded_ticker", "ticker"),
        Index("idx_excluded_scanned_date", "scanned_date"),
    )
    
    def __repr__(self) -> str:
        return f"<ExcludedStock(ticker={self.ticker}, scanned_date={self.scanned_date})>"


class TrackerAnalysisSnapshot(Base):
    """Latest tracker analysis snapshot per ticker."""

    __tablename__ = "tracker_analysis_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, unique=True, index=True)
    tracker_name = Column(String(100), nullable=True, index=True)
    analysis = Column(JSON, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    __table_args__ = (
        Index("idx_tracker_snapshot_ticker", "ticker"),
        Index("idx_tracker_snapshot_tracker", "tracker_name"),
    )

    def __repr__(self) -> str:
        return f"<TrackerAnalysisSnapshot(ticker={self.ticker}, tracker={self.tracker_name})>"


class TrackedStock(Base):
    """Stocks being actively tracked."""
    
    __tablename__ = "tracked_stocks"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, unique=True, index=True)
    tracker_name = Column(String(100), nullable=False, default="Default", index=True)
    created_on = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    dropped_on = Column(DateTime, nullable=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    __table_args__ = (
        Index("idx_tracked_ticker", "ticker"),
        Index("idx_tracked_created_on", "created_on"),
        Index("idx_tracked_is_active", "is_active"),
        Index("idx_tracked_tracker_name", "tracker_name"),
    )
    
    def __repr__(self) -> str:
        status = "ACTIVE" if self.is_active else f"DROPPED ({self.dropped_on})"
        return f"<TrackedStock(ticker={self.ticker}, {status})>"


class CorporateEvent(Base):
    """Corporate event extracted from SEC filings."""
    
    __tablename__ = "corporate_events"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # Company identifiers
    ticker = Column(String(20), nullable=False, index=True)
    cik = Column(String(10), nullable=False, index=True)
    
    # Event classification
    event_type = Column(String(50), nullable=False, index=True)
    event_category = Column(String(50), nullable=False, index=True)
    sentiment = Column(String(20), nullable=False, index=True)
    urgency = Column(String(20), nullable=False, index=True)
    
    # Filing details
    form_type = Column(String(20), nullable=False)
    filing_date = Column(DateTime, nullable=False, index=True)
    accession_number = Column(String(25), nullable=False, unique=True)
    item_codes = Column(Text)  # JSON array
    
    # Description
    title = Column(String(500))
    description = Column(Text, nullable=False)
    snippet = Column(Text)
    
    # Quantitative data (when applicable)
    amount = Column(Float)
    shares = Column(Integer)
    price_per_share = Column(Float)
    percent_of_float = Column(Float)
    
    # Entities
    counterparty = Column(String(200))
    agent = Column(String(200))
    
    # Analysis
    confidence = Column(Float)
    tags = Column(Text)  # JSON array
    
    # URLs
    filing_url = Column(Text)
    sec_url = Column(Text)
    
    # Timestamps
    detected_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    
    __table_args__ = (
        Index("idx_ce_ticker", "ticker"),
        Index("idx_ce_cik", "cik"),
        Index("idx_ce_event_type", "event_type"),
        Index("idx_ce_event_category", "event_category"),
        Index("idx_ce_filing_date", "filing_date"),
        Index("idx_ce_sentiment", "sentiment"),
        Index("idx_ce_urgency", "urgency"),
        Index("idx_ce_form_type", "form_type"),
        Index("idx_ce_detected_at", "detected_at"),
        Index("idx_ce_ticker_date", "ticker", "filing_date"),
        Index("idx_ce_urgency_date", "urgency", "filing_date"),
        Index("idx_ce_ticker_category", "ticker", "event_category"),
    )
    
    def __repr__(self) -> str:
        return f"<CorporateEvent(ticker={self.ticker}, type={self.event_type}, date={self.filing_date})>"


class ReverseSplitFetchLog(Base):
    """Tracks reverse split history fetch attempts for each ticker."""

    __tablename__ = "reverse_split_fetch_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, unique=True, index=True)
    last_fetched_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    fetch_status = Column(String(20), nullable=False, default="success")
    fetch_attempts = Column(Integer, nullable=False, default=1)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return (
            f"<ReverseSplitFetchLog(ticker={self.ticker}, status={self.fetch_status}, "
            f"last_fetched_at={self.last_fetched_at})>"
        )


class ContextSnapshot(Base):
    """High-frequency macro/context tape snapshots persisted for live signals."""

    __tablename__ = "context_snapshots"
    __table_args__ = (
        Index("idx_context_feature_metric_time", "feature_name", "metric", "timestamp"),
        Index("idx_context_symbol_time", "symbol", "timestamp"),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    feature_name = Column(String(64), nullable=False, index=True)
    symbol = Column(String(32), nullable=False, index=True)
    metric = Column(String(32), nullable=False, index=True)
    value = Column(Float, nullable=False)
    source = Column(String(32), nullable=False, default="ibkr")
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        return (
            f"<ContextSnapshot(feature={self.feature_name}, metric={self.metric}, "
            f"value={self.value}, ts={self.timestamp})>"
        )


class MacroSeriesValue(Base):
    """Time-series storage for macro data (FRED, CBOE, etc.)."""

    __tablename__ = "macro_series_values"
    __table_args__ = (
        Index("idx_macro_series_id_ts", "series_id", "timestamp", unique=True),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    series_id = Column(String(64), nullable=False, index=True)
    series_name = Column(String(128), nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    value = Column(Float, nullable=False)
    units = Column(String(32), nullable=True)
    source = Column(String(32), nullable=False, default="fred")
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        return (
            f"<MacroSeriesValue(series_id={self.series_id}, ts={self.timestamp}, value={self.value})>"
        )


class LiveSignalEvent(Base):
    """Signal triggers emitted by the live opportunistic engine."""

    __tablename__ = "live_signal_events"
    __table_args__ = (
        Index("idx_signal_name_time", "signal_name", "created_at"),
        Index("idx_signal_ticker_status", "ticker", "status"),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    signal_name = Column(String(64), nullable=False, index=True)
    ticker = Column(String(32), nullable=False, index=True)
    regime = Column(String(64), nullable=True)
    direction = Column(String(16), nullable=True)
    probability = Column(Float, nullable=True)
    expected_move = Column(Float, nullable=True)
    horizon_minutes = Column(Integer, nullable=False, default=10)
    option_contract = Column(JSON, nullable=True)
    status = Column(String(16), nullable=False, default="shadow")  # shadow, paper, live
    realized_move = Column(Float, nullable=True)
    pnl = Column(Float, nullable=True)
    metadata_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return f"<LiveSignalEvent(signal={self.signal_name}, ticker={self.ticker}, status={self.status})>"


class RegimeState(Base):
    """Stores minute-level regime labels derived from context features."""

    __tablename__ = "regime_states"
    __table_args__ = (
        Index("idx_regime_timestamp", "timestamp"),
        Index("idx_regime_label", "label"),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    label = Column(String(32), nullable=False, index=True)
    confidence = Column(Float, nullable=True)
    feature_snapshot = Column(JSON, nullable=True)
    cluster_state = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        return f"<RegimeState(ts={self.timestamp}, label={self.label}, conf={self.confidence})>"


class PriceDiscoveryPrediction(Base):
    """
    Stores price discovery predictions for calibration and learning.
    
    This table tracks:
    - Predictions made (fair value, confidence factors)
    - Actual outcomes (future prices)
    - Calibration metrics (accuracy, errors)
    
    Used to build empirical probability distributions and calibrate confidence scores.
    """
    
    __tablename__ = "price_discovery_predictions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, index=True)
    prediction_date = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    
    # Input data snapshot
    current_price = Column(Float, nullable=False)
    daily_bars_count = Column(Integer, nullable=False)
    intraday_bars_count = Column(Integer, nullable=True)
    
    # Confidence factors (inputs to calibration)
    volume_profile_quality = Column(String(20), nullable=True)  # excellent, good, fair, poor
    spread_pct = Column(Float, nullable=True)
    vwap_convergence_pct = Column(Float, nullable=True)
    volume_efficiency = Column(Float, nullable=True)
    
    # Prediction outputs
    fair_value = Column(Float, nullable=False)
    raw_confidence_score = Column(Float, nullable=False)  # Original 0-100 score
    inefficiency_pct = Column(Float, nullable=True)
    is_overpriced = Column(Boolean, nullable=True)
    is_underpriced = Column(Boolean, nullable=True)
    
    # Calibrated outputs (filled after calibration)
    calibrated_confidence = Column(Float, nullable=True)  # Calibrated probability
    fair_value_std = Column(Float, nullable=True)  # Standard deviation estimate
    fair_value_95_lower = Column(Float, nullable=True)  # 95% CI lower bound
    fair_value_95_upper = Column(Float, nullable=True)  # 95% CI upper bound
    probability_overpriced = Column(Float, nullable=True)  # Calibrated probability
    
    # Outcome tracking (filled when outcome is known)
    outcome_date = Column(DateTime, nullable=True, index=True)  # When outcome was measured
    outcome_price = Column(Float, nullable=True)  # Actual price at outcome_date
    outcome_days_forward = Column(Integer, nullable=True)  # Days forward from prediction
    
    # Error metrics (calculated after outcome)
    fair_value_error_pct = Column(Float, nullable=True)  # (fair_value - outcome_price) / outcome_price * 100
    fair_value_error_abs = Column(Float, nullable=True)  # abs(fair_value - outcome_price)
    within_95_ci = Column(Boolean, nullable=True)  # Whether outcome fell within 95% CI
    prediction_correct = Column(Boolean, nullable=True)  # Whether overpriced/underpriced prediction was correct
    
    # Metadata
    full_analysis_data = Column(Text, nullable=True)  # JSON string of full analysis
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    
    __table_args__ = (
        Index("idx_pd_ticker_date", "ticker", "prediction_date"),
        Index("idx_pd_outcome_date", "outcome_date"),
        Index("idx_pd_volume_quality", "volume_profile_quality"),
        Index("idx_pd_calibrated", "calibrated_confidence"),
    )
    
    def __repr__(self) -> str:
        return f"<PriceDiscoveryPrediction(ticker={self.ticker}, date={self.prediction_date}, fair_value={self.fair_value})>"
    
    # Relationships
    signal_parameters = relationship("PriceDiscoverySignalParameter", back_populates="prediction", cascade="all, delete-orphan")
    signal_results = relationship("PriceDiscoverySignalResult", back_populates="prediction", cascade="all, delete-orphan")
    options_chain_snapshot = relationship("PriceDiscoveryOptionsChain", back_populates="prediction", uselist=False, cascade="all, delete-orphan")


class MonitoredTicker(Base):
    """
    Monitored tickers for price discovery collector service.
    
    Stores list of tickers to monitor for automated price discovery data collection.
    """
    __tablename__ = "monitored_tickers"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, unique=True)
    enabled = Column(Boolean, nullable=False, default=True)
    priority = Column(Integer, default=0)  # Higher = more important (for ordering)
    notes = Column(Text)  # Optional notes about why this ticker is monitored
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    
    __table_args__ = (
        Index("idx_monitored_tickers_enabled", "enabled", "priority"),
        Index("idx_monitored_tickers_ticker", "ticker"),
    )
    
    def __repr__(self) -> str:
        return f"<MonitoredTicker(ticker={self.ticker}, enabled={self.enabled}, priority={self.priority})>"


class PriceDiscoverySignalParameter(Base):
    """
    Stores parameters used to calculate price discovery signals.
    
    This allows tracking which parameters were used for each signal calculation,
    enabling parameter optimization and reproducibility.
    """
    
    __tablename__ = "price_discovery_signal_parameters"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    prediction_id = Column(Integer, ForeignKey("price_discovery_predictions.id"), nullable=False, index=True)
    signal_name = Column(String(50), nullable=False, index=True)
    signal_category = Column(String(30), nullable=False, index=True)  # 'options', 'volume', 'advanced'
    
    # Parameters (stored as JSON for flexibility)
    parameters = Column(Text, nullable=True)  # JSON string of parameters
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    prediction = relationship("PriceDiscoveryPrediction", back_populates="signal_parameters")
    
    __table_args__ = (
        Index("idx_signal_params_prediction", "prediction_id"),
        Index("idx_signal_params_name", "signal_name"),
        Index("idx_signal_params_category", "signal_category"),
    )
    
    def __repr__(self) -> str:
        return f"<PriceDiscoverySignalParameter(signal={self.signal_name}, category={self.signal_category})>"


class PriceDiscoverySignalResult(Base):
    """
    Stores calculated signal results and metrics.
    
    This enables historical tracking of signal values and analysis
    of signal performance over time.
    """
    
    __tablename__ = "price_discovery_signal_results"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    prediction_id = Column(Integer, ForeignKey("price_discovery_predictions.id"), nullable=False, index=True)
    signal_name = Column(String(50), nullable=False, index=True)
    signal_category = Column(String(30), nullable=False, index=True)  # 'options', 'volume', 'advanced'
    
    # Primary result value (main signal output)
    result_value = Column(Float, nullable=True, index=True)
    
    # Additional metrics (stored as JSON for flexibility)
    metrics = Column(Text, nullable=True)  # JSON string of additional metrics
    
    # Interpretation/status
    interpretation = Column(Text, nullable=True)
    signal_strength = Column(String(20), nullable=True)  # 'strong', 'moderate', 'weak', 'neutral'
    signal_direction = Column(String(20), nullable=True)  # 'bullish', 'bearish', 'neutral'
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    prediction = relationship("PriceDiscoveryPrediction", back_populates="signal_results")
    
    __table_args__ = (
        Index("idx_signal_results_prediction", "prediction_id"),
        Index("idx_signal_results_name", "signal_name"),
        Index("idx_signal_results_category", "signal_category"),
        Index("idx_signal_results_value", "result_value"),
    )
    
    def __repr__(self) -> str:
        return f"<PriceDiscoverySignalResult(signal={self.signal_name}, value={self.result_value})>"


class PriceDiscoveryOptionsChain(Base):
    """
    Stores options chain snapshot used for options signal calculations.
    
    This enables tracking options market conditions at the time of prediction.
    """
    
    __tablename__ = "price_discovery_options_chain"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    prediction_id = Column(Integer, ForeignKey("price_discovery_predictions.id"), nullable=False, unique=True, index=True)
    
    # Chain metadata
    underlying_price = Column(Float, nullable=True)
    total_contracts = Column(Integer, nullable=True)
    total_expirations = Column(Integer, nullable=True)
    chain_timestamp = Column(DateTime, nullable=True)
    
    # Aggregated metrics
    total_call_volume = Column(Integer, nullable=True)
    total_put_volume = Column(Integer, nullable=True)
    total_call_oi = Column(Integer, nullable=True)
    total_put_oi = Column(Integer, nullable=True)
    total_call_delta = Column(Float, nullable=True)
    total_put_delta = Column(Float, nullable=True)
    total_gamma = Column(Float, nullable=True)
    total_theta = Column(Float, nullable=True)
    total_vega = Column(Float, nullable=True)
    
    # Full chain data (JSON)
    chain_data = Column(Text, nullable=True)  # JSON string of full options chain
    
    # Timestamps
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    prediction = relationship("PriceDiscoveryPrediction", back_populates="options_chain_snapshot")
    
    __table_args__ = (
        Index("idx_options_chain_prediction", "prediction_id"),
    )
    
    def __repr__(self) -> str:
        return f"<PriceDiscoveryOptionsChain(prediction_id={self.prediction_id}, contracts={self.total_contracts})>"


class TreasurySpreadSnapshot(Base):
    """
    Historical snapshots of Treasury market liquidity data from IBKR.
    
    Captures bid-ask spreads for Treasury futures (ZN, ZB, ZF, ZT) and ETFs (TLT, IEF, SHY)
    to track market liquidity stress over time.
    """

    __tablename__ = "treasury_spread_snapshots"
    __table_args__ = (
        Index("idx_treasury_spread_ts", "timestamp"),
        Index("idx_treasury_spread_symbol", "symbol"),
        Index("idx_treasury_spread_type", "instrument_type"),
        Index("idx_treasury_spread_symbol_ts", "symbol", "timestamp"),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    
    # Instrument identification
    symbol = Column(String(10), nullable=False, index=True)  # ZN, ZB, TLT, etc.
    instrument_type = Column(String(20), nullable=False, index=True)  # 'futures' or 'etf'
    instrument_name = Column(String(100), nullable=True)  # "10-Year Treasury Note"
    tenor = Column(Integer, nullable=True)  # Years to maturity reference
    
    # Quote data
    bid = Column(Float, nullable=True)
    ask = Column(Float, nullable=True)
    last = Column(Float, nullable=True)
    volume = Column(BigInteger, nullable=True)
    
    # Spread metrics
    spread_ticks = Column(Float, nullable=True)  # For futures (in 32nds)
    spread_bps = Column(Float, nullable=True)  # Basis points
    spread_cents = Column(Float, nullable=True)  # For ETFs
    
    # Aggregate liquidity assessment
    liquidity_status = Column(String(20), nullable=True)  # 'flowing', 'tight', 'stressed'
    
    # Metadata
    source = Column(String(32), nullable=False, default="ibkr")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        return (
            f"<TreasurySpreadSnapshot(symbol={self.symbol}, ts={self.timestamp}, "
            f"spread_bps={self.spread_bps})>"
        )


class TreasuryLiquiditySummary(Base):
    """
    Aggregated Treasury market liquidity summary snapshots.
    
    Stores the overall liquidity assessment computed from individual instrument spreads.
    """

    __tablename__ = "treasury_liquidity_summaries"
    __table_args__ = (
        Index("idx_treasury_liq_ts", "timestamp"),
        Index("idx_treasury_liq_status", "liquidity_status"),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    
    # Aggregate metrics
    avg_futures_spread_bps = Column(Float, nullable=True)
    avg_etf_spread_bps = Column(Float, nullable=True)
    max_futures_spread_bps = Column(Float, nullable=True)
    max_etf_spread_bps = Column(Float, nullable=True)
    
    # Overall assessment
    liquidity_status = Column(String(20), nullable=False)  # 'flowing', 'tight', 'stressed'
    
    # Counts
    futures_count = Column(Integer, nullable=True)
    etf_count = Column(Integer, nullable=True)
    
    # Full snapshot data (JSON)
    futures_data = Column(JSON, nullable=True)  # Full futures spread dict
    etf_data = Column(JSON, nullable=True)  # Full ETF spread dict
    
    # Metadata
    source = Column(String(32), nullable=False, default="ibkr")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        return (
            f"<TreasuryLiquiditySummary(ts={self.timestamp}, status={self.liquidity_status}, "
            f"avg_futures={self.avg_futures_spread_bps}bps)>"
        )


class GammaFractalAnalysis(Base):
    """Persisted snapshot of Gamma-Fractal diagnostics for calibration and analytics."""

    __tablename__ = "gamma_fractal_analysis"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, index=True)
    as_of = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    current_price = Column(Float, nullable=True)

    fractal_status = Column(String(20), nullable=True)
    fractal_state = Column(String(50), nullable=True)
    hurst = Column(Float, nullable=True)
    fractal_reason = Column(Text, nullable=True)
    fractal_layer = Column(JSON, nullable=True)

    liquidity_status = Column(String(20), nullable=True)
    liquidity_state = Column(String(50), nullable=True)
    liquidity_reason = Column(Text, nullable=True)
    liquidity_layer = Column(JSON, nullable=True)

    gamma_status = Column(String(20), nullable=True)
    gamma_state = Column(String(50), nullable=True)
    gamma_reason = Column(Text, nullable=True)
    positive_gamma_strike = Column(Float, nullable=True)
    positive_gamma_gex = Column(Float, nullable=True)
    negative_gamma_strike = Column(Float, nullable=True)
    negative_gamma_gex = Column(Float, nullable=True)
    strike_wall = Column(JSON, nullable=True)
    gamma_layer = Column(JSON, nullable=True)

    vwap_status = Column(String(20), nullable=True)
    vwap = Column(Float, nullable=True)
    vwap_upper_band = Column(Float, nullable=True)
    vwap_lower_band = Column(Float, nullable=True)
    vwap_context = Column(JSON, nullable=True)

    trigger_status = Column(String(20), nullable=True)
    triggered = Column(Boolean, nullable=True)
    entry_hint = Column(String(200), nullable=True)
    prerequisites = Column(JSON, nullable=True)
    v_trigger = Column(JSON, nullable=True)

    full_payload = Column(JSON, nullable=True)


class IBKRPriceData(Base):
    """
    IBKR historical price data for RL training.
    
    Stores daily OHLCV data harvested from Interactive Brokers.
    Used for Money Rotation RL agent training with 10+ years of history.
    """
    
    __tablename__ = "ibkr_price_data"
    __table_args__ = (
        Index("idx_ibkr_symbol_date", "symbol", "date", unique=True),
        Index("idx_ibkr_date", "date"),
        Index("idx_ibkr_symbol", "symbol"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False, index=True)
    date = Column(DateTime, nullable=False, index=True)
    
    # OHLCV data
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(BigInteger, nullable=True)
    
    # Additional data from IBKR
    average = Column(Float, nullable=True)  # VWAP
    bar_count = Column(Integer, nullable=True)  # Number of trades
    
    # Metadata
    bar_size = Column(String(20), nullable=False, default="1 day")
    source = Column(String(32), nullable=False, default="ibkr")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    
    def __repr__(self) -> str:
        return f"<IBKRPriceData(symbol={self.symbol}, date={self.date}, close={self.close})>"


class EODHDPriceData(Base):
    """
    EODHD historical price data for RL training.
    
    Stores intraday 5-minute bars (and other intervals) harvested from EODHD API.
    Used to fill gaps in IBKR data, especially TLT data (49% missing before 2016).
    """
    
    __tablename__ = "eodhd_price_data"
    __table_args__ = (
        Index("idx_eodhd_symbol_date_bar_size", "symbol", "date", "bar_size", unique=True),
        Index("idx_eodhd_date", "date"),
        Index("idx_eodhd_symbol", "symbol"),
        Index("idx_eodhd_symbol_bar_size", "symbol", "bar_size"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False, index=True)
    date = Column(DateTime, nullable=False, index=True)  # TIMESTAMP for intraday bars
    
    # OHLCV data
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    adjusted_close = Column(Float, nullable=True)  # EODHD provides adjusted_close
    volume = Column(BigInteger, nullable=True)
    
    # Metadata
    bar_size = Column(String(20), nullable=False, default="5 mins")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    
    def __repr__(self) -> str:
        return f"<EODHDPriceData(symbol={self.symbol}, date={self.date}, close={self.close})>"


class MarketRegimeClassification(Base):
    """
    Stores pre-calculated daily market regime classifications.
    
    This table caches regime calculations to avoid recalculating on every API request.
    Regimes are calculated once per day and stored here for fast retrieval.
    """
    
    __tablename__ = "market_regime_classifications"
    __table_args__ = (
        Index("idx_regime_classification_timestamp", "timestamp", unique=True),
        Index("idx_regime_classification_regime", "regime_name"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)  # Date (daily)
    
    # Regime classification
    regime_name = Column(String(64), nullable=False, index=True)  # e.g., "LIQUIDITY_CRISIS", "BOND_BEAR_MARKET"
    regime_description = Column(Text, nullable=True)
    confidence = Column(Float, nullable=False)  # 0.0-1.0
    
    # Input indicators (for reproducibility and debugging)
    move_index = Column(Float, nullable=True)
    vix = Column(Float, nullable=True)
    fed_funds = Column(Float, nullable=True)
    yield_2y = Column(Float, nullable=True)
    correlation_20d = Column(Float, nullable=True)
    cpi_headline_yoy = Column(Float, nullable=True)
    cpi_core_yoy = Column(Float, nullable=True)
    spread_2y_10y = Column(Float, nullable=True)
    spread_3m_10y = Column(Float, nullable=True)
    spy_return = Column(Float, nullable=True)
    
    # Additional metadata
    indicators_snapshot = Column(JSON, nullable=True)  # Full snapshot of all indicators
    metadata_json = Column(JSON, nullable=True)  # Additional metadata (percentiles, transitions, etc.)
    
    # Timestamps
    calculated_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    
    def __repr__(self) -> str:
        return (
            f"<MarketRegimeClassification(ts={self.timestamp}, "
            f"regime={self.regime_name}, conf={self.confidence:.2f})>"
        )


# =============================================================================
# AUTHENTICATION & AUTHORIZATION MODELS
# =============================================================================

class User(Base):
    """User account for authentication and authorization."""
    
    __tablename__ = "users"
    __table_args__ = (
        Index("idx_user_email", "email", unique=True),
        Index("idx_user_username", "username", unique=True),
        Index("idx_user_subscription_tier", "subscription_tier"),
        Index("idx_user_is_active", "is_active"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    username = Column(String(100), nullable=False, unique=True, index=True)
    hashed_password = Column(String(255), nullable=False)
    
    # Subscription & Access
    subscription_tier = Column(String(50), nullable=False, default="free", index=True)  # free, basic, premium, enterprise
    subscription_status = Column(String(50), nullable=False, default="active")  # active, cancelled, expired, trial
    subscription_expires_at = Column(DateTime, nullable=True)
    trial_ends_at = Column(DateTime, nullable=True)
    
    # Account Status
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    is_verified = Column(Boolean, nullable=False, default=False)
    is_superuser = Column(Boolean, nullable=False, default=False)
    
    # Email Verification
    email_verification_token = Column(String(255), nullable=True, unique=True, index=True)
    email_verification_sent_at = Column(DateTime(timezone=True), nullable=True)
    email_verification_expires_at = Column(DateTime(timezone=True), nullable=True)
    
    # Password Reset
    password_reset_token = Column(String(255), nullable=True, unique=True, index=True)
    password_reset_sent_at = Column(DateTime(timezone=True), nullable=True)
    password_reset_expires_at = Column(DateTime(timezone=True), nullable=True)
    
    # Profile
    full_name = Column(String(255), nullable=True)
    company = Column(String(255), nullable=True)
    
    # Metadata
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    
    # Relationships
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    user_permissions = relationship(
        "UserPermission", 
        back_populates="user", 
        primaryjoin="User.id == UserPermission.user_id",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.email}, tier={self.subscription_tier})>"


class RefreshToken(Base):
    """Refresh tokens for JWT authentication."""
    
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("idx_refresh_token_token", "token", unique=True),
        Index("idx_refresh_token_user_id", "user_id"),
        Index("idx_refresh_token_expires_at", "expires_at"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    token = Column(String(255), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    revoked_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="refresh_tokens")
    
    def __repr__(self) -> str:
        return f"<RefreshToken(user_id={self.user_id}, expires_at={self.expires_at})>"


class ChartAgentSession(Base):
    """One chat session per user for the Macro Assistant (persistent context)."""

    __tablename__ = "chart_agent_sessions"
    __table_args__ = (
        Index("idx_chart_agent_session_user", "user_id"),
        Index("idx_chart_agent_session_updated", "updated_at"),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    # Optional human-friendly name for this session (auto-generated from first user message)
    name = Column(String(200), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", backref="chart_agent_sessions")
    messages = relationship(
        "ChartAgentMessage",
        back_populates="session",
        order_by="ChartAgentMessage.created_at",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<ChartAgentSession(id={self.id}, user_id={self.user_id})>"


class ChartAgentMessage(Base):
    """One message in a Macro Assistant chat session."""

    __tablename__ = "chart_agent_messages"
    __table_args__ = (
        Index("idx_chart_agent_message_session", "session_id"),
        Index("idx_chart_agent_message_created", "created_at"),
        {"schema": MARKETDATA_SCHEMA},
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        Integer,
        ForeignKey(f"{MARKETDATA_SCHEMA}.chart_agent_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False)  # 'user' | 'assistant'
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    session = relationship("ChartAgentSession", back_populates="messages")

    def __repr__(self) -> str:
        return f"<ChartAgentMessage(id={self.id}, session_id={self.session_id}, role={self.role})>"


class Permission(Base):
    """Feature permissions that can be assigned to users or subscription tiers."""
    
    __tablename__ = "permissions"
    __table_args__ = (
        Index("idx_permission_name", "name", unique=True),
        Index("idx_permission_category", "category"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True, index=True)  # e.g., "wealth_effect:view", "rl_regime:view"
    category = Column(String(50), nullable=False, index=True)  # e.g., "wealth_effect", "economic_plumbing"
    description = Column(Text, nullable=True)
    
    # Default access by tier
    free_tier = Column(Boolean, nullable=False, default=False)
    basic_tier = Column(Boolean, nullable=False, default=True)
    premium_tier = Column(Boolean, nullable=False, default=True)
    enterprise_tier = Column(Boolean, nullable=False, default=True)
    
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    user_permissions = relationship("UserPermission", back_populates="permission")
    
    def __repr__(self) -> str:
        return f"<Permission(name={self.name}, category={self.category})>"


class UserPermission(Base):
    """Many-to-many relationship between users and permissions (for custom overrides)."""
    
    __tablename__ = "user_permissions"
    __table_args__ = (
        Index("idx_user_permission_user", "user_id", "permission_id", unique=True),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    permission_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.permissions.id"), nullable=False, index=True)
    granted = Column(Boolean, nullable=False, default=True)  # True = grant, False = revoke (override)
    granted_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    granted_by = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=True)  # Admin who granted this
    
    # Relationships
    user = relationship("User", back_populates="user_permissions", foreign_keys=[user_id])
    permission = relationship("Permission", back_populates="user_permissions")
    
    def __repr__(self) -> str:
        return f"<UserPermission(user_id={self.user_id}, permission_id={self.permission_id}, granted={self.granted})>"


# ============================================================================
# COMMUNITY MODELS
# ============================================================================

class Community(Base):
    """Community/group for discussion and sharing."""
    
    __tablename__ = "communities"
    __table_args__ = (
        Index("idx_community_slug", "slug", unique=True),
        Index("idx_community_creator_id", "creator_id"),
        Index("idx_community_visibility", "visibility"),
        Index("idx_community_is_active", "is_active"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), nullable=False, unique=True, index=True)  # URL-friendly identifier
    description = Column(Text, nullable=True)
    visibility = Column(String(20), nullable=False, default="public")  # public/private
    creator_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    
    # Metrics
    member_count = Column(Integer, nullable=False, default=0)  # Cached count
    active_user_threshold_reached = Column(Boolean, nullable=False, default=False)  # 5+ daily active users
    
    # Status
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    
    # Timestamps
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    
    # Relationships
    creator = relationship("User", foreign_keys=[creator_id])
    members = relationship("CommunityMember", back_populates="community", cascade="all, delete-orphan")
    leaders = relationship("CommunityLeader", back_populates="community", cascade="all, delete-orphan")
    votes = relationship("CommunityVote", back_populates="community", cascade="all, delete-orphan")
    activities = relationship("CommunityActivity", back_populates="community", cascade="all, delete-orphan")
    
    def __repr__(self) -> str:
        return f"<Community(id={self.id}, name={self.name}, slug={self.slug})>"


class CommunityMember(Base):
    """Membership relationship between users and communities."""
    
    __tablename__ = "community_members"
    __table_args__ = (
        UniqueConstraint("community_id", "user_id", name="uq_community_member"),
        Index("idx_community_member_user_id", "user_id"),
        Index("idx_community_member_role", "role"),
        Index("idx_community_member_is_active", "is_active"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    community_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.communities.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    role = Column(String(20), nullable=False, default="member")  # member/admin/leader
    
    # Activity tracking
    last_active_at = Column(DateTime, nullable=True)  # Last time user was active in community
    
    # Status
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    
    # Timestamps
    joined_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    community = relationship("Community", back_populates="members")
    user = relationship("User", foreign_keys=[user_id])
    
    def __repr__(self) -> str:
        return f"<CommunityMember(community_id={self.community_id}, user_id={self.user_id}, role={self.role})>"


class CommunityLeader(Base):
    """Current or historical community leaders (elected)."""
    
    __tablename__ = "community_leaders"
    __table_args__ = (
        Index("idx_community_leader_community", "community_id", "is_active"),
        Index("idx_community_leader_user_id", "user_id"),
        Index("idx_community_leader_term_end_date", "term_end_date"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    community_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.communities.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    
    # Election details
    elected_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    term_start_date = Column(Date, nullable=False)  # Start of current term
    term_end_date = Column(Date, nullable=False, index=True)  # End of current term (7 days from start)
    vote_count = Column(Integer, nullable=False, default=0)  # Number of votes received
    
    # Status
    is_active = Column(Boolean, nullable=False, default=True)  # Only one active leader per community
    
    # Relationships
    community = relationship("Community", back_populates="leaders")
    user = relationship("User", foreign_keys=[user_id])
    
    def __repr__(self) -> str:
        return f"<CommunityLeader(community_id={self.community_id}, user_id={self.user_id}, term_end={self.term_end_date})>"


class CommunityVote(Base):
    """Votes cast during leader election cycles."""
    
    __tablename__ = "community_votes"
    __table_args__ = (
        UniqueConstraint("community_id", "election_cycle_date", "voter_user_id", name="uq_community_vote"),
        Index("idx_community_vote_candidate", "candidate_user_id"),
        Index("idx_community_vote_cycle", "community_id", "election_cycle_date"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    community_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.communities.id"), nullable=False, index=True)
    election_cycle_date = Column(Date, nullable=False)  # Start date of election cycle
    candidate_user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    voter_user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False)
    
    # Timestamp
    voted_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    community = relationship("Community", back_populates="votes")
    candidate = relationship("User", foreign_keys=[candidate_user_id])
    voter = relationship("User", foreign_keys=[voter_user_id])
    
    def __repr__(self) -> str:
        return f"<CommunityVote(community_id={self.community_id}, cycle={self.election_cycle_date}, candidate={self.candidate_user_id})>"


class CommunityActivity(Base):
    """Daily activity tracking for communities (tracks active users)."""
    
    __tablename__ = "community_activities"
    __table_args__ = (
        UniqueConstraint("community_id", "user_id", "activity_date", "activity_type", name="uq_community_activity"),
        Index("idx_community_activity_community_date", "community_id", "activity_date"),
        Index("idx_community_activity_user_date", "user_id", "activity_date"),
        {"schema": MARKETDATA_SCHEMA},
    )
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    community_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.communities.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey(f"{MARKETDATA_SCHEMA}.users.id"), nullable=False, index=True)
    activity_date = Column(Date, nullable=False, index=True)  # UTC date of activity
    activity_type = Column(String(20), nullable=False, default="page_view")  # page_view/post/comment/etc.
    activity_count = Column(Integer, nullable=False, default=1)  # Aggregate count
    
    # Timestamp
    last_activity_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    
    # Relationships
    community = relationship("Community", back_populates="activities")
    user = relationship("User", foreign_keys=[user_id])
    
    def __repr__(self) -> str:
        return f"<CommunityActivity(community_id={self.community_id}, user_id={self.user_id}, date={self.activity_date})>"
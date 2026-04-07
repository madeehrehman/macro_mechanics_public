"""Analytics engine for the Wealth Effect Intelligence Module.

Computes:
- Wealth Composition Ratio (Equity/Real Estate)
- Equity Risk Premium (ERP) using REAL historical P/E data from Shiller
- MOVE/TLT Divergence Score
- Alert signals and market intelligence summary
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd
from loguru import logger

from macro_mechanics.config import DatabaseSettings

from .data_provider import WealthEffectDataProvider, DEFAULT_FORWARD_PE
from .historical_pe import (
    calculate_historical_erp,
    get_pe_at_date,
    fetch_shiller_data,
    HISTORICAL_ERP_MARKERS,
    get_erp_context,
)
from .models import (
    calculate_market_regime,
    ChartDataPoint,
    EquityRiskPremiumData,
    HouseholdBalanceSheet,
    MoveTltDivergenceData,
    ScatterDataPoint,
    WealthCompositionData,
    WealthEffectAnalysis,
    WealthEffectSummary,
)
from .regime_persistence import RegimePersistenceTracker, RegimeState
from .percentile_calculator import HistoricalPercentileCalculator
from .regime_transition_predictor import RegimeTransitionPredictor
from .regime_hmm import RegimeHMM
from macro_mechanics.database.models import MarketRegimeClassification
from macro_mechanics.database.session import marketdata_session_scope


class WealthEffectAnalyzer:
    """Analyzes wealth effect indicators and generates alerts."""

    def __init__(
        self,
        database_settings: DatabaseSettings,
        enable_regime_persistence: bool = False,  # Disabled by default - regimes belong in Liquidity Map
        min_persistence_days: int = 5,
        enable_percentiles: bool = False,  # Disabled by default - not part of Wealth Effect
        enable_transition_prediction: bool = False,  # Disabled by default
        transition_model_path: Optional[Path] = None,
        enable_hmm_validation: bool = False,  # Disabled by default
    ):
        """
        Initialize analyzer.
        
        NOTE: Regime classification features are disabled by default.
        Regimes belong in Liquidity Map feature, not Wealth Effect.
        Wealth Effect focuses on: Wealth Composition, ERP, MOVE/TLT Divergence.
        
        Args:
            database_settings: Database configuration
            enable_regime_persistence: Whether to enable regime persistence tracking (default: False)
            min_persistence_days: Minimum days regime must persist before switching (default: 5)
            enable_percentiles: Whether to use percentile-based thresholds (default: False)
            enable_transition_prediction: Whether to enable transition prediction (default: False)
            transition_model_path: Path to saved transition predictor model (optional)
            enable_hmm_validation: Whether to enable HMM validation (default: False)
        """
        self.database_settings = database_settings
        self.data_provider = WealthEffectDataProvider(database_settings)
        
        # Regime tracking disabled by default - not part of Wealth Effect
        self.enable_regime_persistence = enable_regime_persistence
        if enable_regime_persistence:
            self.regime_tracker = RegimePersistenceTracker(
                min_persistence_days=min_persistence_days,
                confidence_ema_alpha=0.3,
                hysteresis_factor=0.1,
            )
            logger.warning("Regime persistence tracking enabled - this belongs in Liquidity Map feature")
        else:
            self.regime_tracker = None
        
        # Percentile calculator disabled by default
        self.enable_percentiles = enable_percentiles
        if enable_percentiles:
            self.percentile_calculator = HistoricalPercentileCalculator(database_settings)
            logger.warning("Percentile-based thresholds enabled - this belongs in Liquidity Map feature")
        else:
            self.percentile_calculator = None
        
        # Transition predictor disabled by default
        self.enable_transition_prediction = enable_transition_prediction
        if enable_transition_prediction:
            self.transition_predictor = RegimeTransitionPredictor(
                use_ml=True,
                model_path=transition_model_path,
            )
            logger.warning("Regime transition prediction enabled - this belongs in Liquidity Map feature")
        else:
            self.transition_predictor = None
        
        # HMM validation disabled by default
        self.enable_hmm_validation = enable_hmm_validation
        if enable_hmm_validation:
            self.hmm_model = RegimeHMM(n_regimes=5, use_ml=True)
            logger.warning("HMM validation enabled - this belongs in Liquidity Map feature")
        else:
            self.hmm_model = None

    def analyze(self) -> WealthEffectAnalysis:
        """
        Run full wealth effect analysis.

        Returns:
            WealthEffectAnalysis with current metrics, history, and chart data
        """
        now = datetime.now(timezone.utc)
        analysis = WealthEffectAnalysis(as_of=now)

        # 1. Wealth Composition Analysis
        logger.info("Analyzing household wealth composition...")
        wealth_history = self._analyze_wealth_composition()
        analysis.wealth_history = wealth_history
        if wealth_history:
            analysis.current_wealth = wealth_history[-1]

        # 2. Equity Risk Premium Analysis
        logger.info("Analyzing equity risk premium...")
        erp_history = self._analyze_equity_risk_premium()
        analysis.erp_history = erp_history
        if erp_history:
            analysis.current_erp = erp_history[-1]

        # 3. MOVE/TLT Divergence Analysis
        logger.info("Analyzing MOVE/TLT divergence...")
        divergence_history = self._analyze_move_tlt_divergence()
        analysis.divergence_history = divergence_history
        if divergence_history:
            analysis.current_divergence = divergence_history[-1]

        # 4. Full Balance Sheet Analysis (NEW: Z.1 B.103)
        logger.info("Analyzing full household balance sheet (B.103)...")
        balance_sheet_history = self._analyze_balance_sheet()
        analysis.balance_sheet_history = balance_sheet_history
        if balance_sheet_history:
            analysis.current_balance_sheet = balance_sheet_history[-1]

        # 5. Generate chart data
        logger.info("Generating chart data...")
        analysis.chart_a_data = self._generate_chart_a_data(wealth_history)
        analysis.chart_b_data = self._generate_chart_b_data(erp_history)
        analysis.chart_c_data = self._generate_chart_c_data(divergence_history)
        analysis.chart_d_data = self._generate_chart_d_data(balance_sheet_history)

        # 6. Add metadata
        analysis.metadata = {
            "wealth_data_points": len(wealth_history),
            "erp_data_points": len(erp_history),
            "divergence_data_points": len(divergence_history),
            "balance_sheet_data_points": len(balance_sheet_history),
            "data_freshness": self.data_provider.check_data_freshness(),
            "regime_persistence_enabled": self.enable_regime_persistence,
        }
        
        # NOTE: Regime classification removed from Wealth Effect
        # Regimes belong in Liquidity Map feature, not Wealth Effect
        # Wealth Effect focuses on: Wealth Composition, ERP, MOVE/TLT Divergence
        analysis.metadata["regime_persistence_enabled"] = False
        analysis.metadata["percentiles_enabled"] = False
        analysis.metadata["hmm_validation_enabled"] = False

        return analysis

    def get_summary(self) -> WealthEffectSummary:
        """
        Generate market intelligence summary for alerting.

        Returns:
            WealthEffectSummary with current status and warnings
        """
        now = datetime.now(timezone.utc)
        warnings = []

        # Get current metrics
        wealth_ratio = 0.0
        erp_pct = 0.0
        correlation = 0.0
        tlt_52w_low = None
        current_tlt = None

        # Wealth composition
        wealth_history = self._analyze_wealth_composition()
        if wealth_history:
            current = wealth_history[-1]
            wealth_ratio = current.wealth_ratio
            if wealth_ratio >= 1.0:
                warnings.append(f"Equity Overweight: ratio {wealth_ratio:.2f} exceeds 1.0")
            if current.warning_level == "extreme":
                warnings.append("EXTREME: Historical wealth flip levels detected")

        # ERP
        erp_history = self._analyze_equity_risk_premium()
        if erp_history:
            current_erp = erp_history[-1]
            erp_pct = current_erp.erp
            if current_erp.erp_status == "speculative_peak":
                warnings.append(f"Speculative Peak: ERP at {erp_pct:.2f}% (below 0.5%)")
            elif current_erp.erp_status == "negative_premium":
                warnings.append(f"CRITICAL: Negative risk premium ({erp_pct:.2f}%)")

        # MOVE/TLT Divergence
        divergence_history = self._analyze_move_tlt_divergence()
        if divergence_history:
            current_div = divergence_history[-1]
            correlation = current_div.correlation_20d
            tlt_52w_low = current_div.tlt_52w_low
            current_tlt = current_div.tlt_price
            signal = current_div.divergence_signal
            if signal == "orderly_liquidity_decay":
                warnings.append("Orderly Liquidity Decay detected")
            elif signal == "divergence_building":
                warnings.append("MOVE/TLT divergence building")

        # Determine status levels
        wealth_flip_status = "Active" if wealth_ratio >= 1.0 else "Inactive"

        if correlation < -0.2 or (divergence_history and divergence_history[-1].divergence_signal):
            liquidity_regime = "Fragile"
        else:
            liquidity_regime = "Stable"

        # Mean reversion proximity based on historical percentile
        if wealth_ratio >= 1.15:
            mean_reversion_proximity = "High"
        elif wealth_ratio >= 1.0:
            mean_reversion_proximity = "Medium"
        else:
            mean_reversion_proximity = "Low"

        # Calculate volume-weighted TLT support levels
        target_tlt_support = None
        secondary_support = None
        volume_poc = None
        support_strength = None
        
        vw_support = self.data_provider.calculate_volume_weighted_support(lookback_days=252)
        if vw_support:
            target_tlt_support = vw_support.get("primary_support")
            secondary_support = vw_support.get("secondary_support")
            volume_poc = vw_support.get("volume_poc")
            support_strength = vw_support.get("support_strength")
            current_tlt = vw_support.get("current_price") or current_tlt
            logger.debug(
                f"Volume-weighted support: primary=${target_tlt_support}, "
                f"secondary=${secondary_support}, POC=${volume_poc}, "
                f"strength={support_strength}"
            )
        elif tlt_52w_low:
            # Fallback to simple calculation if volume analysis fails
            target_tlt_support = round(tlt_52w_low * 0.95, 2)
            logger.warning("Using fallback support calculation (5% below 52w low)")

        return WealthEffectSummary(
            timestamp=now,
            wealth_flip_status=wealth_flip_status,
            liquidity_regime=liquidity_regime,
            mean_reversion_proximity=mean_reversion_proximity,
            target_tlt_support=target_tlt_support,
            wealth_ratio=wealth_ratio,
            erp_pct=erp_pct,
            move_tlt_correlation=correlation,
            tlt_52w_low=tlt_52w_low,
            current_tlt=current_tlt,
            secondary_support=secondary_support,
            volume_poc=volume_poc,
            support_strength=support_strength,
            warnings=warnings,
        )

    def _analyze_wealth_composition(self) -> List[WealthCompositionData]:
        """Analyze household wealth composition history."""
        df = self.data_provider.get_household_wealth_history()
        if df.empty:
            return []

        history = []
        for _, row in df.iterrows():
            data = WealthCompositionData(
                timestamp=row["timestamp"].to_pydatetime(),
                equity_value=row["equities"],
                real_estate_value=row["real_estate"],
                net_worth=row["net_worth"],
            )
            history.append(data)

        return history

    def _analyze_balance_sheet(self) -> List[HouseholdBalanceSheet]:
        """Analyze full Z.1 B.103 household balance sheet history."""
        df = self.data_provider.get_full_balance_sheet()
        if df.empty:
            logger.warning("No balance sheet data available - run FRED refresh with new series")
            return []

        def safe_float(val, default=0.0) -> float:
            """Convert value to float, handling NaN and missing values."""
            if val is None or pd.isna(val):
                return default
            return float(val)

        history = []
        for _, row in df.iterrows():
            try:
                data = HouseholdBalanceSheet(
                    timestamp=row["timestamp"].to_pydatetime(),
                    total_assets=safe_float(row.get("total_assets")),
                    equities=safe_float(row.get("equities")),
                    real_estate=safe_float(row.get("real_estate")),
                    pensions=safe_float(row.get("pensions")),
                    deposits=safe_float(row.get("deposits")),
                    total_liabilities=safe_float(row.get("total_liabilities")),
                    mortgages=safe_float(row.get("mortgages")),
                    consumer_credit=safe_float(row.get("consumer_credit")),
                    net_worth=safe_float(row.get("net_worth")),
                )
                history.append(data)
            except Exception as e:
                logger.debug(f"Skipping balance sheet row due to error: {e}")
                continue

        logger.info(f"Generated {len(history)} quarters of balance sheet history")
        return history

    def _analyze_equity_risk_premium(self) -> List[EquityRiskPremiumData]:
        """
        Analyze equity risk premium history using REAL Shiller P/E data.
        
        This uses actual historical P/E ratios from Robert Shiller's dataset,
        which contains monthly S&P 500 earnings data since 1871.
        
        ERP = Earnings Yield - 10Y Treasury Yield
             = (1/PE) - 10Y Yield
        """
        logger.info("Fetching actual historical P/E data from Shiller...")
        
        # Get real historical ERP data
        df_erp = calculate_historical_erp(
            start_date=datetime(1990, 1, 1, tzinfo=timezone.utc),
            end_date=datetime.now(timezone.utc),
        )
        
        if df_erp.empty:
            logger.warning("No Shiller data available, falling back to estimation")
            return self._analyze_equity_risk_premium_fallback()
        
        history = []
        
        # Pre-fetch 10Y yields for dates missing rate_gs10 (especially for extended multpl.com data)
        missing_yield_dates = []
        for _, row in df_erp.iterrows():
            if pd.isna(row.get('rate_gs10')) and pd.notna(row.get('pe10')):
                missing_yield_dates.append(row['date'])
        
        yield_lookup = {}
        if missing_yield_dates:
            logger.info(f"Fetching 10Y yields for {len(missing_yield_dates)} dates with missing yield data (extended CAPE data)")
            df_yield = self.data_provider.get_ten_year_yield_history()
            if not df_yield.empty:
                df_yield = df_yield.set_index("timestamp")
                for missing_date in missing_yield_dates:
                    # Normalize date for lookup
                    if hasattr(missing_date, 'to_pydatetime'):
                        missing_dt = missing_date.to_pydatetime()
                    else:
                        missing_dt = missing_date
                    if missing_dt.tzinfo is None:
                        missing_dt = missing_dt.replace(tzinfo=timezone.utc)
                    
                    # Find nearest yield (within 30 days)
                    nearest_dates = df_yield.index[df_yield.index >= (missing_dt - timedelta(days=30))]
                    if len(nearest_dates) > 0:
                        nearest_date = nearest_dates[0]
                        yield_lookup[missing_date] = float(df_yield.loc[nearest_date, "ten_year_yield"])
                        logger.debug(f"Filled yield for {missing_date.strftime('%Y-%m-%d')}: {yield_lookup[missing_date]:.2f}%")
        
        for _, row in df_erp.iterrows():
            try:
                # Use CAPE (PE10) for more stable valuations
                # Traditional trailing PE spikes during crises when earnings collapse
                # (e.g., GFC 2009 had P/E > 100 because earnings went nearly to zero)
                # CAPE uses 10-year average real earnings, which is more meaningful
                pe = row.get('pe10')  # CAPE is preferred
                if pd.isna(pe) or pe <= 0:
                    pe = row.get('pe')  # Fallback to trailing PE
                if pd.isna(pe) or pe <= 0:
                    continue
                
                # Get actual 10Y yield from Shiller data, or from lookup for extended data
                ten_yr = row.get('rate_gs10')
                if pd.isna(ten_yr):
                    # Try lookup for extended CAPE data
                    date_key = row['date']
                    if date_key in yield_lookup:
                        ten_yr = yield_lookup[date_key]
                        logger.debug(f"Using fetched yield {ten_yr:.2f}% for {date_key.strftime('%Y-%m-%d')}")
                    else:
                        # Skip only if we can't find yield (but log warning for extended data)
                        if pd.notna(pe):  # We have CAPE but no yield
                            logger.warning(
                                f"Skipping {date_key.strftime('%Y-%m-%d')}: has CAPE={pe:.2f} but no 10Y yield available"
                            )
                        continue
                
                # Calculate earnings yield from CAPE (not from trailing PE)
                # This gives us cyclically-adjusted earnings yield
                earnings_yield = (1 / pe) * 100
                
                # Calculate ERP = Cyclically Adjusted Earnings Yield - 10Y Yield
                erp = earnings_yield - ten_yr
                
                data = EquityRiskPremiumData(
                    timestamp=row['date'].to_pydatetime() if hasattr(row['date'], 'to_pydatetime') else row['date'],
                    forward_pe=float(pe),
                    ten_year_yield=float(ten_yr),
                )
                # Override with actual ERP calculation
                data._erp_override = float(erp)
                data._earnings_yield_override = float(earnings_yield)
                
                history.append(data)
                
            except Exception as e:
                logger.debug(f"Skipping row due to error: {e}")
                continue
        
        if not history:
            logger.warning("No valid ERP history generated, using fallback")
            return self._analyze_equity_risk_premium_fallback()
        
        logger.info(f"Generated {len(history)} months of Shiller ERP history")
        
        # Extend with recent data (Oct 2023 to present) using FRED + yfinance
        history = self._extend_erp_to_current(history)
        
        logger.info(f"Extended to {len(history)} months including current data")
        
        # Enrich with 2Y yield data
        history = self._enrich_with_2y_yields(history)
        
        # Enrich with 3M yield data (most reliable recession indicator)
        history = self._enrich_with_3m_yields(history)
        
        # Enrich with 6M yield data
        history = self._enrich_with_6m_yields(history)
        
        # Enrich with 30Y yield data
        history = self._enrich_with_30y_yields(history)
        
        # Log key historical markers for verification
        self._log_erp_verification(history)
        
        return history
    
    def _enrich_with_2y_yields(self, history: List[EquityRiskPremiumData]) -> List[EquityRiskPremiumData]:
        """
        Enrich ERP history with 2-Year Treasury yields from FRED.
        
        2Y yields are available from FRED (DGS2) starting from June 1976.
        """
        if not history:
            return history
        
        # Get date range from history
        min_date = min(h.timestamp for h in history)
        max_date = max(h.timestamp for h in history)
        
        # Fetch 2Y yields
        df_2y = self.data_provider.get_two_year_yield_history(min_date, max_date)
        
        if df_2y.empty:
            logger.warning("No 2Y yield data available, skipping enrichment")
            return history
        
        # Create a lookup dict with monthly granularity
        df_2y = df_2y.set_index("timestamp")
        df_2y_monthly = df_2y.resample("ME").last().dropna()
        
        yield_2y_lookup = {}
        for ts, row in df_2y_monthly.iterrows():
            # Key by year-month
            key = (ts.year, ts.month)
            yield_2y_lookup[key] = row["two_year_yield"]
        
        # Enrich history
        enriched_count = 0
        for item in history:
            key = (item.timestamp.year, item.timestamp.month)
            if key in yield_2y_lookup:
                item.two_year_yield = yield_2y_lookup[key]
                enriched_count += 1
        
        logger.info(f"Enriched {enriched_count}/{len(history)} ERP data points with 2Y yields")
        return history
    
    def _enrich_with_3m_yields(self, history: List[EquityRiskPremiumData]) -> List[EquityRiskPremiumData]:
        """
        Enrich ERP history with 3-Month Treasury yields from FRED.
        
        3M yields are available from FRED (DGS3MO) starting from January 1982.
        The 3M-10Y spread is the most reliable recession predictor (Estrella-Mishkin research).
        """
        if not history:
            return history
        
        # Get date range from history
        min_date = min(h.timestamp for h in history)
        max_date = max(h.timestamp for h in history)
        
        # Fetch 3M yields
        df_3m = self.data_provider.get_three_month_yield_history(min_date, max_date)
        
        if df_3m.empty:
            logger.warning("No 3M yield data available, skipping enrichment")
            return history
        
        # Create a lookup dict with monthly granularity
        df_3m = df_3m.set_index("timestamp")
        df_3m_monthly = df_3m.resample("ME").last().dropna()
        
        yield_3m_lookup = {}
        for ts, row in df_3m_monthly.iterrows():
            # Key by year-month
            key = (ts.year, ts.month)
            yield_3m_lookup[key] = row["three_month_yield"]
        
        # Enrich history
        enriched_count = 0
        for item in history:
            key = (item.timestamp.year, item.timestamp.month)
            if key in yield_3m_lookup:
                item.three_month_yield = yield_3m_lookup[key]
                enriched_count += 1
        
        logger.info(f"Enriched {enriched_count}/{len(history)} ERP data points with 3M yields")
        return history
    
    def _enrich_with_6m_yields(self, history: List[EquityRiskPremiumData]) -> List[EquityRiskPremiumData]:
        """
        Enrich ERP history with 6-Month Treasury yields from FRED.
        
        6M yields are available from FRED (DGS6MO) starting from December 1981.
        """
        if not history:
            return history
        
        # Get date range from history
        min_date = min(h.timestamp for h in history)
        max_date = max(h.timestamp for h in history)
        
        # Fetch 6M yields
        df_6m = self.data_provider.get_six_month_yield_history(min_date, max_date)
        
        if df_6m.empty:
            logger.warning("No 6M yield data available, skipping enrichment")
            return history
        
        # Create a lookup dict with monthly granularity
        df_6m = df_6m.set_index("timestamp")
        df_6m_monthly = df_6m.resample("ME").last().dropna()
        
        yield_6m_lookup = {}
        for ts, row in df_6m_monthly.iterrows():
            # Key by year-month
            key = (ts.year, ts.month)
            yield_6m_lookup[key] = row["six_month_yield"]
        
        # Enrich history
        enriched_count = 0
        for item in history:
            key = (item.timestamp.year, item.timestamp.month)
            if key in yield_6m_lookup:
                item.six_month_yield = yield_6m_lookup[key]
                enriched_count += 1
        
        logger.info(f"Enriched {enriched_count}/{len(history)} ERP data points with 6M yields")
        return history
    
    def _enrich_with_30y_yields(self, history: List[EquityRiskPremiumData]) -> List[EquityRiskPremiumData]:
        """
        Enrich ERP history with 30-Year Treasury yields from FRED.
        
        30Y yields are available from FRED (DGS30) starting from February 1977.
        """
        if not history:
            return history
        
        # Get date range from history
        min_date = min(h.timestamp for h in history)
        max_date = max(h.timestamp for h in history)
        
        # Fetch 30Y yields
        df_30y = self.data_provider.get_thirty_year_yield_history(min_date, max_date)
        
        if df_30y.empty:
            logger.warning("No 30Y yield data available, skipping enrichment")
            return history
        
        # Create a lookup dict with monthly granularity
        df_30y = df_30y.set_index("timestamp")
        df_30y_monthly = df_30y.resample("ME").last().dropna()
        
        yield_30y_lookup = {}
        for ts, row in df_30y_monthly.iterrows():
            # Key by year-month
            key = (ts.year, ts.month)
            yield_30y_lookup[key] = row["thirty_year_yield"]
        
        # Enrich history
        enriched_count = 0
        for item in history:
            key = (item.timestamp.year, item.timestamp.month)
            if key in yield_30y_lookup:
                item.thirty_year_yield = yield_30y_lookup[key]
                enriched_count += 1
        
        logger.info(f"Enriched {enriched_count}/{len(history)} ERP data points with 30Y yields")
        return history
    
    def _extend_erp_to_current(self, history: List[EquityRiskPremiumData]) -> List[EquityRiskPremiumData]:
        """
        Extend Shiller historical data to current date using FRED yields and extended CAPE data.
        
        Note: calculate_historical_erp() already extends with multpl.com CAPE data,
        so this method only fills gaps where we have yields but missing CAPE values.
        We use CAPE from extended data (not forward P/E) to maintain consistency.
        """
        if not history:
            return history
        
        # Find the last date in history (should already include extended CAPE from multpl.com)
        last_history_date = max(h.timestamp for h in history)
        logger.info(f"History data ends at: {last_history_date.strftime('%Y-%m')}")
        
        # Get extended CAPE data to use actual CAPE values (not forward P/E)
        from .historical_pe import get_extended_cape_data
        df_cape = get_extended_cape_data(
            start_date=last_history_date,
            end_date=datetime.now(timezone.utc)
        )
        
        # Get FRED yield history for dates after last history date
        df_yield = self.data_provider.get_ten_year_yield_history()
        if df_yield.empty:
            logger.warning("No FRED yield data available for extension")
            return history
        
        # Filter to dates after last history date
        df_yield = df_yield.set_index("timestamp")
        df_yield = df_yield[df_yield.index > last_history_date]
        
        if df_yield.empty:
            logger.info("No new yield data to extend with - history already covers all available dates")
            return history
        
        # Check if extended CAPE data already covers this period
        # If so, we shouldn't need to extend further (calculate_historical_erp already did it)
        if not df_cape.empty:
            last_cape_date = df_cape['date'].max()
            last_yield_date = df_yield.index.max()
            if last_cape_date >= last_yield_date:
                logger.info(
                    f"Extended CAPE data (ends {last_cape_date.strftime('%Y-%m')}) "
                    f"already covers yield data period (ends {last_yield_date.strftime('%Y-%m')}). "
                    f"Skipping extension."
                )
                return history
        
        # Resample to monthly (month-end) - this groups by month and takes the last value
        df_monthly = df_yield.resample("ME").last().dropna()
        
        # Normalize index timezone to avoid comparison issues
        # Convert to timezone-naive if needed
        if df_monthly.index.tz is not None:
            df_monthly.index = df_monthly.index.tz_localize(None)
        if df_yield.index.tz is not None:
            df_yield.index = df_yield.index.tz_localize(None)
        
        # Ensure we include the latest available month even if incomplete
        # FRED monthly data might have dates like 2025-11-01 instead of 2025-11-30
        now = datetime.now(timezone.utc)
        latest_yield_date = df_yield.index.max()
        latest_yield_value = df_yield.iloc[-1]["ten_year_yield"]
        
        # Get the month-end for the latest data point (timezone-naive)
        latest_month_end = pd.Timestamp(latest_yield_date.year, latest_yield_date.month, 1) + pd.offsets.MonthEnd(0)
        if latest_month_end.tz is not None:
            latest_month_end = latest_month_end.tz_localize(None)
        
        # If the latest month isn't in the resampled data, add it
        if latest_month_end not in df_monthly.index:
            df_monthly.loc[latest_month_end] = latest_yield_value
            logger.debug(f"Added incomplete month {latest_month_end.strftime('%Y-%m')} with value from {latest_yield_date.strftime('%Y-%m-%d')}")
        
        # Also check if we should add current month (if different from latest)
        current_month_end = pd.Timestamp(now.year, now.month, 1) + pd.offsets.MonthEnd(0)
        if current_month_end.tz is not None:
            current_month_end = current_month_end.tz_localize(None)
        if current_month_end > latest_month_end and current_month_end not in df_monthly.index:
            # Use latest available value for current month
            df_monthly.loc[current_month_end] = latest_yield_value
            logger.debug(f"Added current month {current_month_end.strftime('%Y-%m')} using latest value")
        
        # Create CAPE lookup from extended data
        cape_lookup = {}
        if not df_cape.empty and 'pe10' in df_cape.columns:
            df_cape_indexed = df_cape.set_index('date')
            for date, cape_row in df_cape_indexed.iterrows():
                if pd.notna(cape_row.get('pe10')):
                    # Normalize date for lookup (month-end)
                    if hasattr(date, 'to_pydatetime'):
                        date_dt = date.to_pydatetime()
                    else:
                        date_dt = date
                    if date_dt.tzinfo is None:
                        date_dt = date_dt.replace(tzinfo=timezone.utc)
                    # Use month-end for lookup
                    month_end = pd.Timestamp(date_dt.year, date_dt.month, 1) + pd.offsets.MonthEnd(0)
                    if month_end.tz is not None:
                        month_end = month_end.tz_localize(None)
                    cape_lookup[month_end] = float(cape_row['pe10'])
            logger.info(f"Created CAPE lookup with {len(cape_lookup)} values from extended data")
        
        # Get fallback forward P/E only if CAPE not available
        fallback_pe = self.data_provider.get_sp500_forward_pe()
        logger.info(f"Fallback forward P/E (if CAPE unavailable): {fallback_pe:.1f}x")
        
        # Add new data points
        new_points = 0
        for ts, row in df_monthly.iterrows():
            ten_yr = row["ten_year_yield"]
            
            # Use CAPE from extended data if available, otherwise fallback to forward P/E
            if ts in cape_lookup:
                pe = cape_lookup[ts]
                logger.debug(f"Using CAPE={pe:.2f} from extended data for {ts.strftime('%Y-%m')}")
            else:
                # Fallback to forward P/E (this should rarely happen if extended data is working)
                pe = fallback_pe
                logger.debug(f"Using fallback forward P/E={pe:.2f} for {ts.strftime('%Y-%m')} (CAPE not in extended data)")
            
            # Calculate ERP
            earnings_yield = (1 / pe) * 100
            erp = earnings_yield - ten_yr
            
            # Ensure timestamp is timezone-aware for EquityRiskPremiumData
            if isinstance(ts, pd.Timestamp):
                ts_dt = ts.to_pydatetime()
                if ts_dt.tzinfo is None:
                    ts_dt = ts_dt.replace(tzinfo=timezone.utc)
            else:
                ts_dt = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
            
            data = EquityRiskPremiumData(
                timestamp=ts_dt,
                forward_pe=pe,
                ten_year_yield=ten_yr,
            )
            data._erp_override = float(erp)
            data._earnings_yield_override = float(earnings_yield)
            
            history.append(data)
            new_points += 1
        
        # Get max date safely (index is now timezone-naive)
        max_date = df_monthly.index.max()
        if isinstance(max_date, pd.Timestamp):
            max_date_str = max_date.strftime('%Y-%m-%d')
        else:
            max_date_str = str(max_date)
        logger.info(f"Added {new_points} new ERP data points from FRED (latest: {max_date_str})")
        return history
    
    def _log_erp_verification(self, history: List[EquityRiskPremiumData]) -> None:
        """Log key historical ERP values for verification."""
        key_dates = {
            'Dot-Com Peak (Mar 2000)': datetime(2000, 3, 1, tzinfo=timezone.utc),
            'GFC Bottom (Mar 2009)': datetime(2009, 3, 1, tzinfo=timezone.utc),
            'COVID Crash (Mar 2020)': datetime(2020, 3, 1, tzinfo=timezone.utc),
            'Current': datetime.now(timezone.utc),
        }
        
        for name, target_date in key_dates.items():
            # Find nearest data point
            nearest = min(history, key=lambda x: abs(x.timestamp - target_date))
            if hasattr(nearest, '_erp_override'):
                erp = nearest._erp_override
            else:
                erp = nearest.erp
            logger.info(f"ERP at {name}: PE={nearest.forward_pe:.1f}x, 10Y={nearest.ten_year_yield:.2f}%, ERP={erp:.2f}%")
    
    def _analyze_equity_risk_premium_fallback(self) -> List[EquityRiskPremiumData]:
        """
        Fallback ERP analysis using FRED data when Shiller data unavailable.
        
        Uses yield-based P/E estimation with market drawdown adjustments.
        """
        logger.warning("Using fallback ERP estimation (Shiller data unavailable)")
        
        # Get 10Y yield history
        df_yield = self.data_provider.get_ten_year_yield_history()
        if df_yield.empty:
            return []

        # Get current forward P/E
        current_pe = self.data_provider.get_sp500_forward_pe()
        
        history = []

        # Resample to monthly for reasonable chart density
        df_yield = df_yield.set_index("timestamp")
        df_monthly = df_yield.resample("ME").last().dropna()

        for ts, row in df_monthly.iterrows():
            ten_yr = row["ten_year_yield"]

            # Simple estimation (for fallback only)
            # Use historical average P/E of 16.5 as baseline
            # Adjust for yield environment
            current_yield = 4.3
            yield_diff = ten_yr - current_yield
            estimated_pe = 16.5 - (yield_diff * 1.5)  # More conservative adjustment
            estimated_pe = max(10.0, min(35.0, estimated_pe))

            data = EquityRiskPremiumData(
                timestamp=ts.to_pydatetime(),
                forward_pe=estimated_pe,
                ten_year_yield=ten_yr,
            )
            history.append(data)

        return history

    def _analyze_move_tlt_divergence(self) -> List[MoveTltDivergenceData]:
        """Analyze MOVE/TLT divergence history."""
        df = self.data_provider.get_move_tlt_merged()
        if df is None or df.empty:
            return []

        history = []
        for _, row in df.iterrows():
            # Handle NaN values
            if pd.isna(row.get("correlation_20d")):
                continue

            try:
                # Handle SPY return and close (may not exist if SPY data unavailable)
                spy_ret = None
                if "spy_return" in row and pd.notna(row.get("spy_return")):
                    spy_ret = float(row["spy_return"])
                
                spy_cls = None
                if "spy_close" in row and pd.notna(row.get("spy_close")):
                    spy_cls = float(row["spy_close"])
                
                vix_val = None
                if "vix" in row and pd.notna(row.get("vix")):
                    vix_val = float(row["vix"])
                
                # Extract regime classification inputs
                fed_funds = float(row["fed_funds"]) if pd.notna(row.get("fed_funds")) else None
                yield_2y = float(row["yield_2y"]) if pd.notna(row.get("yield_2y")) else None
                yield_6m = float(row["yield_6m"]) if pd.notna(row.get("yield_6m")) else None
                yield_3m = float(row["yield_3m"]) if pd.notna(row.get("yield_3m")) else None
                cpi_headline = float(row["cpi_headline_yoy"]) if pd.notna(row.get("cpi_headline_yoy")) else None
                cpi_core = float(row["cpi_core_yoy"]) if pd.notna(row.get("cpi_core_yoy")) else None
                spread_2y_6m = float(row["spread_2y_6m"]) if pd.notna(row.get("spread_2y_6m")) else None
                spread_2y_10y = float(row["spread_2y_10y"]) if pd.notna(row.get("spread_2y_10y")) else None
                spread_3m_10y = float(row["spread_3m_10y"]) if pd.notna(row.get("spread_3m_10y")) else None
                
                data = MoveTltDivergenceData(
                    timestamp=datetime.combine(row["Date"], datetime.min.time()).replace(tzinfo=timezone.utc),
                    move_index=float(row["move_index"]) if pd.notna(row["move_index"]) else 80.0,
                    tlt_price=float(row["tlt_close"]) if pd.notna(row["tlt_close"]) else 0.0,
                    tlt_daily_return=float(row["tlt_return"]) if pd.notna(row["tlt_return"]) else 0.0,
                    correlation_20d=float(row["correlation_20d"]),
                    tlt_52w_low=float(row["tlt_52w_low"]) if pd.notna(row.get("tlt_52w_low")) else 0.0,
                    tlt_52w_high=float(row["tlt_52w_high"]) if pd.notna(row.get("tlt_52w_high")) else 0.0,
                    ten_year_yield=float(row["ten_year_yield"]) if pd.notna(row.get("ten_year_yield")) else 4.0,
                    spy_return=spy_ret,
                    spy_close=spy_cls,
                    vix=vix_val,
                    # Regime classification inputs
                    fed_funds=fed_funds,
                    yield_2y=yield_2y,
                    yield_6m=yield_6m,
                    yield_3m=yield_3m,
                    cpi_headline_yoy=cpi_headline,
                    cpi_core_yoy=cpi_core,
                    spread_2y_6m=spread_2y_6m,
                    spread_2y_10y=spread_2y_10y,
                    spread_3m_10y=spread_3m_10y,
                )
                history.append(data)
            except (ValueError, KeyError) as e:
                logger.debug(f"Skipping row due to error: {e}")
                continue

        return history

    def _generate_chart_a_data(
        self, wealth_history: List[WealthCompositionData]
    ) -> List[ChartDataPoint]:
        """
        Generate Chart A data: Stacked area of Equities vs Real Estate as % of Total.

        Shows the "Mean Reversion" visualization from 1990 to present.
        """
        chart_data = []

        for item in wealth_history:
            point = ChartDataPoint(
                date=item.timestamp.strftime("%Y-%m-%d"),
                timestamp=item.timestamp,
                values={
                    "equity_pct": item.equity_pct_of_assets,
                    "real_estate_pct": item.real_estate_pct_of_assets,
                    "wealth_ratio": item.wealth_ratio,
                },
                metadata={
                    "warning_level": item.warning_level,
                    "equity_value_t": item.equity_value,
                    "real_estate_value_t": item.real_estate_value,
                },
            )
            chart_data.append(point)

        return chart_data

    def _generate_chart_b_data(
        self, erp_history: List[EquityRiskPremiumData]
    ) -> List[ChartDataPoint]:
        """
        Generate Chart B data: 10Y Yield overlay with CAPE-based valuation.

        Shows the "Pressure Gauge" with CAPE zones for historically accurate valuation.
        CAPE (Shiller P/E10) is the PRIMARY valuation signal.
        ERP is included as a secondary reference.
        """
        chart_data = []

        for item in erp_history:
            # Use actual values from Shiller data
            erp_value = item.erp
            earnings_yield = item.earnings_yield
            cape = item.forward_pe  # This is CAPE from Shiller data
            
            values_dict = {
                "ten_year_yield": item.ten_year_yield,
                "cape": cape,  # Shiller CAPE (P/E10)
                "erp": erp_value,
                "adjusted_erp": item.adjusted_erp,
                "earnings_yield": earnings_yield,
            }
            
            # Add 2Y yield if available
            if item.two_year_yield is not None:
                values_dict["two_year_yield"] = item.two_year_yield
            
            # Add 3M yield if available (most reliable recession indicator)
            if item.three_month_yield is not None:
                values_dict["three_month_yield"] = item.three_month_yield
            
            # Add 6M yield if available
            if item.six_month_yield is not None:
                values_dict["six_month_yield"] = item.six_month_yield
            
            # Add 30Y yield if available
            if item.thirty_year_yield is not None:
                values_dict["thirty_year_yield"] = item.thirty_year_yield
            
            point = ChartDataPoint(
                date=item.timestamp.strftime("%Y-%m-%d"),
                timestamp=item.timestamp,
                values=values_dict,
                metadata={
                    "forward_pe": cape,
                    "cape_zone": item.cape_zone,  # CAPE-based valuation (primary)
                    "yield_regime": item.yield_regime,
                    "erp_status": item.erp_status,  # Now based on CAPE
                    "raw_erp_status": item.raw_erp_status,  # ERP-based (secondary)
                    "is_actual_data": item._erp_override is not None,
                },
            )
            chart_data.append(point)

        return chart_data

    def _generate_chart_c_data(
        self, divergence_history: List[MoveTltDivergenceData]
    ) -> List[ScatterDataPoint]:
        """
        Generate Chart C data: MOVE vs TLT divergence scatter plot.

        Shows MOVE/TLT divergence analysis with:
        - X-axis: MOVE Index (bond volatility)
        - Y-axis: TLT daily return
        - Color: MOVE index level (volatility context)
        - Yield band: 10Y yield context
        
        NOTE: This is Wealth Effect analysis - focuses on divergence signals,
        NOT market regime classification. Regimes belong in Liquidity Map feature.
        """
        chart_data = []
        
        for item in divergence_history:
            point = ScatterDataPoint(
                date=item.timestamp.strftime("%Y-%m-%d"),
                move_index=item.move_index,
                tlt_return=item.tlt_daily_return,
                ten_year_yield=item.ten_year_yield,
                yield_band=item.yield_band,
                spy_return=item.spy_return,
                spy_close=item.spy_close,
                correlation_20d=item.correlation_20d,
                tlt_price=item.tlt_price,
                vix=item.vix,
                # No regime classification - that belongs in Liquidity Map
                regime=None,  # Removed - not relevant to Wealth Effect
                regime_confidence=None,  # Removed
                fed_funds=None,  # Removed - not needed for divergence analysis
                yield_2y=None,  # Removed - not needed for divergence analysis
                cpi_yoy=None,  # Removed - not needed for divergence analysis
                spread_2y_10y=None,  # Removed - not needed for divergence analysis
                spread_3m_10y=None,  # Removed - not needed for divergence analysis
            )
            chart_data.append(point)

        logger.info(f"Generated {len(chart_data)} MOVE/TLT divergence data points (no regime classification)")
        return chart_data

    def _generate_chart_d_data(
        self, balance_sheet_history: List[HouseholdBalanceSheet]
    ) -> List[ChartDataPoint]:
        """
        Generate Chart D data: Full B.103 Balance Sheet visualization.

        Shows:
        - Asset allocation over time (stacked area: equities, real estate, pensions, deposits)
        - Leverage metrics (line overlay: leverage ratio, mortgage LTV)
        - Risk indicators (consumer credit stress)
        """
        chart_data = []

        for item in balance_sheet_history:
            point = ChartDataPoint(
                date=item.timestamp.strftime("%Y-%m-%d"),
                timestamp=item.timestamp,
                values={
                    # Asset values (trillions)
                    "total_assets": round(item.total_assets, 2),
                    "equities": round(item.equities, 2),
                    "real_estate": round(item.real_estate, 2),
                    "pensions": round(item.pensions, 2),
                    "deposits": round(item.deposits, 2),
                    # Liability values (trillions)
                    "total_liabilities": round(item.total_liabilities, 2),
                    "mortgages": round(item.mortgages, 2),
                    "consumer_credit": round(item.consumer_credit, 2),
                    # Net worth
                    "net_worth": round(item.net_worth, 2),
                    # Allocation percentages
                    "equity_allocation_pct": round(item.equity_allocation_pct, 1),
                    "real_estate_allocation_pct": round(item.real_estate_allocation_pct, 1),
                    "pension_allocation_pct": round(item.pension_allocation_pct, 1),
                    "deposit_allocation_pct": round(item.deposit_allocation_pct, 1),
                    # Risk ratios
                    "leverage_ratio": round(item.leverage_ratio * 100, 1),  # As percentage
                    "mortgage_ltv": round(item.mortgage_ltv * 100, 1),  # As percentage
                    "credit_to_deposits": round(item.credit_to_deposits * 100, 1),  # As percentage
                    "liquid_ratio": round(item.liquid_ratio * 100, 1),  # As percentage
                },
                metadata={
                    "leverage_status": item.leverage_status,
                    "liquidity_status": item.liquidity_status,
                },
            )
            chart_data.append(point)

        return chart_data

    def calculate_historical_percentile(
        self,
        current_ratio: float,
        history: List[WealthCompositionData],
    ) -> float:
        """Calculate where current wealth ratio falls in historical distribution."""
        if not history:
            return 50.0

        ratios = [item.wealth_ratio for item in history]
        below_count = sum(1 for r in ratios if r < current_ratio)
        percentile = (below_count / len(ratios)) * 100

        return round(percentile, 1)


"""Analytics engine for the Money Supply Intelligence Module.

Computes:
- M2 Money Stock and YoY % change
- M2 Velocity
- Liquidity Impulse (M2 YoY % - CPI YoY %)
- Net Liquidity Tracker (Fed Assets - TGA - RRP)
- Money Multiplier (M2 / Monetary Base)
- M2 Growth Status (Expansionary/Restrictive/Neutral)
- Economic Regime Classification (based on M2 and Velocity patterns)

Academic References:
- Anderson, R. G., Bordo, M. D., & Duca, J. V. (2016). Money and velocity during financial crises.
  NBER Working Paper 22100.
- Federal Reserve Bank of St. Louis: M2 monetary aggregate and velocity data
- Research on M2 velocity pro-cyclical behavior and regime classification
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd
from loguru import logger

from macro_mechanics.config import DatabaseSettings

from .data_provider import MoneySupplyDataProvider
from .models import (
    ChartDataPoint,
    MoneySupplyAnalysis,
    MoneySupplyKPIs,
    MoneySupplySummary,
)

# Configuration
EXPANSIONARY_THRESHOLD = 5.0  # M2 YoY % > 5% = Expansionary
RESTRICTIVE_THRESHOLD = 2.0  # M2 YoY % < 2% = Restrictive


class MoneySupplyAnalyzer:
    """Analyzes money supply indicators and generates insights."""

    def __init__(self, database_settings: DatabaseSettings):
        self.database_settings = database_settings
        self.data_provider = MoneySupplyDataProvider(database_settings)

    @staticmethod
    def _normalize_timestamp(df: pd.DataFrame, timestamp_col: str = "timestamp") -> pd.DataFrame:
        """
        Normalize timestamp column to datetime64[ns, UTC] to ensure consistent precision.
        
        This fixes issues where different data sources or database backends return
        timestamps with different precisions (e.g., datetime64[us, UTC] vs datetime64[s, UTC]).
        """
        if df.empty or timestamp_col not in df.columns:
            return df
        
        df = df.copy()
        # Convert to datetime if not already
        df[timestamp_col] = pd.to_datetime(df[timestamp_col], utc=True)
        # Normalize to nanoseconds (pandas default precision)
        # This ensures all timestamps have the same dtype regardless of source
        df[timestamp_col] = df[timestamp_col].astype('datetime64[ns, UTC]')
        return df

    def analyze(self) -> MoneySupplyAnalysis:
        """
        Run full money supply analysis.

        Returns:
            MoneySupplyAnalysis with current metrics, history, and chart data
        """
        now = datetime.now(timezone.utc)
        
        # Fetch all data
        logger.info("Fetching money supply data...")
        start_date = datetime.now(timezone.utc) - pd.Timedelta(days=365 * 10)
        
        m2_df = self.data_provider.get_m2_data(start_date=start_date)
        m2v_df = self.data_provider.get_m2_velocity_data(start_date=start_date)
        monetary_base_df = self.data_provider.get_monetary_base_data(start_date=start_date)
        fed_assets_df = self.data_provider.get_fed_assets_data(start_date=start_date)
        tga_df = self.data_provider.get_tga_data(start_date=start_date)
        rrp_df = self.data_provider.get_rrp_data(start_date=start_date)
        fedfunds_df = self.data_provider.get_fed_funds_data(start_date=start_date)
        cpi_df = self.data_provider.get_cpi_data(start_date=start_date)
        real_gdp_df = self.data_provider.get_real_gdp_data(start_date=start_date)
        spy_df = self.data_provider.get_spy_data(period="10y")
        
        # Log data availability
        logger.info(f"Data availability - M2: {len(m2_df)}, M2V: {len(m2v_df)}, Base: {len(monetary_base_df)}, "
                   f"Fed Assets: {len(fed_assets_df)}, TGA: {len(tga_df)}, RRP: {len(rrp_df)}, "
                   f"Fed Funds: {len(fedfunds_df)}, CPI: {len(cpi_df)}, Real GDP: {len(real_gdp_df)}, "
                   f"SPY: {len(spy_df) if spy_df is not None else 0}")
        
        # Warn about missing critical data
        if m2_df.empty:
            logger.warning("M2 data is empty - data may need to be refreshed via /api/money-supply/refresh")
        if fed_assets_df.empty or tga_df.empty or rrp_df.empty:
            logger.warning("Net liquidity data is incomplete - Fed Assets, TGA, or RRP data missing")
        
        # Calculate KPIs
        logger.info("Calculating KPIs...")
        kpis = self._calculate_kpis(
            m2_df, m2v_df, monetary_base_df, fed_assets_df, tga_df, rrp_df,
            fedfunds_df, cpi_df
        )
        
        # Generate chart data with enhancements
        logger.info("Generating chart data...")
        # Generate enhanced M2/Velocity data first (needed for regime classification)
        m2_history, m2_velocity_history = self._generate_enhanced_m2_velocity_chart_data(
            m2_df, m2v_df, fed_assets_df, cpi_df, real_gdp_df
        )
        
        # Generate enhanced net liquidity chart data with regime classification and divergence
        net_liquidity_history = self._generate_enhanced_net_liquidity_chart_data(
            fed_assets_df, tga_df, rrp_df, m2_history, spy_df
        )
        # Generate enhanced money multiplier chart data with regime classification and events
        money_multiplier_history = self._generate_enhanced_multiplier_chart_data(
            m2_df, monetary_base_df, m2_history, cpi_df
        )
        fed_funds_history = self._generate_fed_funds_chart_data(fedfunds_df)
        spy_history = self._generate_spy_chart_data(spy_df) if spy_df is not None else []
        
        # Add metadata with data availability info
        data_availability = {
            "m2": len(m2_df),
            "m2v": len(m2v_df),
            "monetary_base": len(monetary_base_df),
            "fed_assets": len(fed_assets_df),
            "tga": len(tga_df),
            "rrp": len(rrp_df),
            "fed_funds": len(fedfunds_df),
            "cpi": len(cpi_df),
            "spy": len(spy_df) if spy_df is not None else 0,
        }
        
        metadata = {
            "m2_data_points": len(m2_df),
            "m2v_data_points": len(m2v_df),
            "data_freshness": self.data_provider.check_data_freshness(),
            "data_availability": data_availability,
            "warnings": [],
        }
        
        # Add warnings for missing data
        if m2_df.empty:
            metadata["warnings"].append("M2 data is missing - please refresh FRED data")
        if m2v_df.empty:
            metadata["warnings"].append("M2 Velocity data is missing")
        if fed_assets_df.empty or tga_df.empty or rrp_df.empty:
            metadata["warnings"].append("Net liquidity calculation requires Fed Assets, TGA, and RRP data")
        if monetary_base_df.empty:
            metadata["warnings"].append("Monetary Base data is missing - Money Multiplier cannot be calculated")
        
        return MoneySupplyAnalysis(
            as_of=now,
            kpis=kpis,
            m2_history=m2_history,
            m2_velocity_history=m2_velocity_history,
            net_liquidity_history=net_liquidity_history,
            money_multiplier_history=money_multiplier_history,
            fed_funds_history=fed_funds_history,
            spy_history=spy_history,
            metadata=metadata,
        )

    def get_summary(self) -> MoneySupplySummary:
        """
        Generate market intelligence summary for alerting.

        Returns:
            MoneySupplySummary with current status and warnings
        """
        now = datetime.now(timezone.utc)
        warnings = []
        
        # Get current metrics from analysis
        analysis = self.analyze()
        kpis = analysis.kpis
        
        # Determine liquidity regime based on impulse
        if kpis.liquidity_impulse is not None:
            if kpis.liquidity_impulse > 0:
                liquidity_regime = "expansionary"
            else:
                liquidity_regime = "restrictive"
        else:
            liquidity_regime = "unknown"
        
        # Generate warnings
        if kpis.m2_growth_status == "expansionary" and kpis.m2_yoy_pct is not None:
            warnings.append(f"EXPANSIONARY: M2 growth at {kpis.m2_yoy_pct:.2f}% (>{EXPANSIONARY_THRESHOLD}%)")
        elif kpis.m2_growth_status == "restrictive" and kpis.m2_yoy_pct is not None:
            warnings.append(f"RESTRICTIVE: M2 growth at {kpis.m2_yoy_pct:.2f}% (<{RESTRICTIVE_THRESHOLD}%)")
        
        if kpis.liquidity_impulse is not None and kpis.liquidity_impulse < 0:
            warnings.append(f"Negative Liquidity Impulse: {kpis.liquidity_impulse:.2f}%")
        
        return MoneySupplySummary(
            timestamp=now,
            m2_growth_status=kpis.m2_growth_status,
            liquidity_regime=liquidity_regime,
            m2_yoy_pct=kpis.m2_yoy_pct,
            liquidity_impulse=kpis.liquidity_impulse,
            net_liquidity=kpis.net_liquidity,
            money_multiplier=kpis.money_multiplier,
            warnings=warnings,
        )

    def _calculate_kpis(
        self,
        m2_df: pd.DataFrame,
        m2v_df: pd.DataFrame,
        monetary_base_df: pd.DataFrame,
        fed_assets_df: pd.DataFrame,
        tga_df: pd.DataFrame,
        rrp_df: pd.DataFrame,
        fedfunds_df: pd.DataFrame,
        cpi_df: pd.DataFrame,
    ) -> MoneySupplyKPIs:
        """Calculate all KPIs."""
        now = datetime.now(timezone.utc)
        
        # M2 Current and YoY
        m2_current = None
        m2_yoy_pct = None
        if not m2_df.empty:
            m2_df = m2_df.sort_values("timestamp")
            # M2SL from FRED is in billions, convert to trillions for display
            m2_current = m2_df["value"].iloc[-1] / 1000
            m2_yoy_pct = self._calculate_yoy_pct_change(m2_df, "value")
        
        # M2 Velocity
        m2_velocity = None
        if not m2v_df.empty:
            m2v_df = m2v_df.sort_values("timestamp")
            m2_velocity = m2v_df["value"].iloc[-1]
        
        # Liquidity Impulse (M2 YoY - CPI YoY)
        liquidity_impulse = None
        if m2_yoy_pct is not None and not cpi_df.empty:
            cpi_yoy_pct = self._calculate_yoy_pct_change(cpi_df, "value")
            if cpi_yoy_pct is not None:
                liquidity_impulse = m2_yoy_pct - cpi_yoy_pct
        
        # M2 Growth Status
        if m2_yoy_pct is not None:
            if m2_yoy_pct > EXPANSIONARY_THRESHOLD:
                m2_growth_status = "expansionary"
            elif m2_yoy_pct < RESTRICTIVE_THRESHOLD:
                m2_growth_status = "restrictive"
            else:
                m2_growth_status = "neutral"
        else:
            m2_growth_status = "unknown"
        
        # Net Liquidity
        net_liquidity = None
        if not fed_assets_df.empty and not tga_df.empty and not rrp_df.empty:
            net_liquidity = self._calculate_net_liquidity(fed_assets_df, tga_df, rrp_df)
        
        # Money Multiplier
        money_multiplier = None
        if not m2_df.empty and not monetary_base_df.empty:
            money_multiplier = self._calculate_money_multiplier(m2_df, monetary_base_df)
        
        # Fed Funds Rate
        fed_funds_rate = None
        if not fedfunds_df.empty:
            fedfunds_df = fedfunds_df.sort_values("timestamp")
            fed_funds_rate = fedfunds_df["value"].iloc[-1]
        
        return MoneySupplyKPIs(
            timestamp=now,
            m2_current=m2_current or 0.0,
            m2_yoy_pct=m2_yoy_pct,
            m2_velocity=m2_velocity,
            liquidity_impulse=liquidity_impulse,
            m2_growth_status=m2_growth_status,
            net_liquidity=net_liquidity,
            money_multiplier=money_multiplier,
            fed_funds_rate=fed_funds_rate,
        )

    def _calculate_yoy_pct_change(
        self, df: pd.DataFrame, value_col: str = "value"
    ) -> Optional[float]:
        """Calculate year-over-year percentage change."""
        if df.empty:
            return None
        
        df = df.sort_values("timestamp").copy()
        
        # Auto-detect frequency
        if len(df) < 2:
            return None
        
        avg_days = (df["timestamp"].iloc[-1] - df["timestamp"].iloc[0]).days / (len(df) - 1)
        
        if avg_days <= 2:
            periods = 252  # Daily
        elif avg_days <= 8:
            periods = 52  # Weekly
        elif avg_days <= 35:
            periods = 12  # Monthly
        elif avg_days <= 95:
            periods = 4  # Quarterly
        else:
            periods = 1  # Annual
        
        if len(df) < periods:
            return None
        
        yoy_pct = df[value_col].pct_change(periods=periods).iloc[-1] * 100
        return yoy_pct if not pd.isna(yoy_pct) else None

    def _calculate_net_liquidity(
        self,
        fed_assets_df: pd.DataFrame,
        tga_df: pd.DataFrame,
        rrp_df: pd.DataFrame,
    ) -> Optional[float]:
        """Calculate Net Liquidity = Fed Assets - TGA - RRP (in billions)."""
        if fed_assets_df.empty or tga_df.empty or rrp_df.empty:
            return None
        
        # Merge on date (nearest match)
        # First, normalize timestamps and rename value columns to avoid conflicts
        fed_assets_renamed = self._normalize_timestamp(fed_assets_df).sort_values("timestamp").copy()
        fed_assets_renamed = fed_assets_renamed.rename(columns={"value": "value_assets"})
        
        tga_renamed = self._normalize_timestamp(tga_df).sort_values("timestamp").copy()
        tga_renamed = tga_renamed.rename(columns={"value": "value_tga"})
        
        rrp_renamed = self._normalize_timestamp(rrp_df).sort_values("timestamp").copy()
        rrp_renamed = rrp_renamed.rename(columns={"value": "value_rrp"})
        
        # Merge step by step
        merged = pd.merge_asof(
            fed_assets_renamed[["timestamp", "value_assets"]],
            tga_renamed[["timestamp", "value_tga"]],
            on="timestamp",
            direction="nearest",
        )
        merged = pd.merge_asof(
            merged,
            rrp_renamed[["timestamp", "value_rrp"]],
            on="timestamp",
            direction="nearest",
        )
        
        # Note: WALCL and WDTGAL are in millions, RRPONTSYD is in billions
        # Convert WALCL and TGA from millions to billions, RRP is already in billions
        merged["value_assets_billions"] = merged["value_assets"] / 1000
        merged["value_tga_billions"] = merged["value_tga"] / 1000
        merged["value_rrp_billions"] = merged["value_rrp"]  # Already in billions
        
        merged["net_liquidity"] = (
            merged["value_assets_billions"] - merged["value_tga_billions"] - merged["value_rrp_billions"]
        )
        
        if merged.empty or merged["net_liquidity"].isna().all():
            return None
        
        return merged["net_liquidity"].iloc[-1]

    def _calculate_money_multiplier(
        self, m2_df: pd.DataFrame, monetary_base_df: pd.DataFrame
    ) -> Optional[float]:
        """Calculate Money Multiplier = M2 / Monetary Base."""
        if m2_df.empty or monetary_base_df.empty:
            return None
        
        # Merge on date (nearest match)
        merged = pd.merge_asof(
            m2_df.sort_values("timestamp"),
            monetary_base_df.sort_values("timestamp"),
            on="timestamp",
            direction="nearest",
            suffixes=("_m2", "_base"),
        )
        
        # M2SL should be in billions, BOGMBASE should be in millions
        # If multiplier >100, M2 is likely stored in millions in DB (need to convert)
        # Expected multiplier range: 3-5 (historically 2.5-4.2)
        # Test with first value to detect unit issue
        if len(merged) > 0:
            test_m2 = merged["value_m2"].iloc[0]
            test_base = merged["value_base"].iloc[0]
            test_multiplier_as_billions = test_m2 / (test_base / 1000)
            
            if test_multiplier_as_billions > 100:
                # M2 is stored in millions in database, convert to billions
                logger.warning(f"M2SL appears to be in millions (test multiplier: {test_multiplier_as_billions:.2f}). Converting to billions.")
                merged["multiplier"] = (merged["value_m2"] / 1000) / (merged["value_base"] / 1000)
            else:
                # M2 is in billions, Base is in millions - convert base to billions
                merged["multiplier"] = merged["value_m2"] / (merged["value_base"] / 1000)
        else:
            merged["multiplier"] = None
        merged = merged[merged["multiplier"].notna()].copy()
        
        if merged.empty:
            return None
        
        return merged["multiplier"].iloc[-1]

    def _generate_m2_chart_data(self, m2_df: pd.DataFrame) -> List[ChartDataPoint]:
        """Generate M2 chart data."""
        chart_data = []
        for _, row in m2_df.iterrows():
            point = ChartDataPoint(
                date=row["timestamp"].strftime("%Y-%m-%d"),
                timestamp=row["timestamp"],
                values={"m2_trillions": row["value"] / 1000},  # Convert to trillions
            )
            chart_data.append(point)
        return chart_data

    def _generate_m2_velocity_chart_data(self, m2v_df: pd.DataFrame) -> List[ChartDataPoint]:
        """Generate M2 Velocity chart data."""
        chart_data = []
        for _, row in m2v_df.iterrows():
            point = ChartDataPoint(
                date=row["timestamp"].strftime("%Y-%m-%d"),
                timestamp=row["timestamp"],
                values={"velocity": row["value"]},
            )
            chart_data.append(point)
        return chart_data

    def _get_historical_events(self) -> List[Dict[str, Any]]:
        """Get historical economic events for chart annotations."""
        return [
            {"date": "2008-09-15", "event": "Lehman Collapse", "type": "crisis"},
            {"date": "2008-11-25", "event": "QE1 Start", "type": "qe"},
            {"date": "2010-11-03", "event": "QE2 Start", "type": "qe"},
            {"date": "2012-09-13", "event": "QE3 Start", "type": "qe"},
            {"date": "2020-03-15", "event": "COVID-19 Fed Response", "type": "crisis"},
            {"date": "2020-03-23", "event": "Unlimited QE", "type": "qe"},
            {"date": "2022-03-16", "event": "Fed Rate Hikes Begin", "type": "policy"},
            {"date": "2023-03-10", "event": "SVB Crisis", "type": "crisis"},
        ]

    def _classify_regime(self, m2_change: float, velocity_change: float, fed_balance_sheet_change: float = 0.0) -> tuple[str, str]:
        """
        Classify economic regime based on M2, Velocity, and Fed Balance Sheet changes (12-month YoY %).
        
        Now accounts for Fed balance sheet expansion/contraction to distinguish:
        - QE-driven hoarding: M2 growth driven by Fed balance sheet expansion
        - Organic expansion: M2 growth from economic activity (not QE-driven)
        
        Verified against historical data:
        - 2020 COVID: M2 +24.4% YoY, Velocity -19%, Fed BS +115% = QE-DRIVEN HOARDING ✓
        - 2021: M2 +12.7% YoY, Velocity +7.9%, Fed BS still expanding = QE-DRIVEN HOARDING
        - 2022: M2 slowing, Velocity recovering, Fed BS contracting = TIGHT MONEY (QT)
        
        Key insights:
        1. During QE/crisis recovery, velocity YoY can be positive (from low base) but still indicate hoarding
           if M2 growth remains elevated (>10%) and is driven by Fed balance sheet expansion.
        2. If M2 is growing but Fed balance sheet is contracting (QT), it's more likely tight money or
           organic expansion (depending on velocity).
        3. Fed balance sheet expansion >20% YoY during QE periods strongly correlates with M2 growth.
        
        Thresholds (based on Federal Reserve historical standards and 2020-2022 data):
        - M2: Normal 5-9% YoY (Fed historical target range 1990), Restrictive <4% YoY (below normal range),
              Expansion >10% YoY, QE >15% YoY, Contraction <0% YoY (negative growth)
        - Velocity: Pro-cyclical, normal -2% to +2% YoY, significant >2% or <-2% YoY
        - Fed Balance Sheet: QE >20% YoY expansion, Normal -5% to +5% YoY, QT <-5% YoY contraction
        
        Federal Reserve Historical M2 Targets:
        - 1990: Target range 5.0-9.0% (FOMC)
        - 1997: Target range 1-5% (FOMC, more restrictive period)
        - Long-term average (2000-2025): 6.3%
        - Current approach: No explicit targets, but <4% considered below normal range
        
        References:
        - Federal Reserve: M2 growth 24.4% (2020), 12.7% (2021)
        - Fed Balance Sheet: $4.2T (Jan 2020) → $8.94T (Mar 2022) = +115% expansion
        - YCharts: M2 Velocity 1.39→1.13 (2020), recovery to 1.16 (2021), 1.26 (2022)
        - Anderson, Bordo, Duca (2016): Money and velocity during financial crises
        - Research: 70-80% correlation between Fed balance sheet and M2 during QE periods
        """
        # === HOARDING/LIQUIDITY TRAP (M2↑ BUT Velocity↓ or QE-driven growth) ===
        # Priority: Check hoarding first, as it's the most critical signal
        # 
        # Historical verification:
        # - 2020: M2 +24.4% YoY, Velocity -19%, Fed BS +115% = QE-DRIVEN HOARDING ✓
        # - 2021: M2 +12.7% YoY, Velocity +7.9%, Fed BS still expanding = QE-DRIVEN HOARDING
        #   Key insight: If Fed balance sheet is expanding rapidly (>20% YoY), M2 growth is QE-driven,
        #   not organic economic expansion, even if velocity is recovering.
        
        # QE-driven crisis hoarding: M2 >15% AND Fed BS expanding >20% AND velocity falling <-2%
        # Catches 2020 COVID: Massive QE + velocity collapse
        if m2_change > 15.0 and fed_balance_sheet_change > 20.0 and velocity_change < -2.0:
            return ("hoarding", "qe_crisis_hoarding")
        # QE-driven hoarding: M2 >12% AND Fed BS expanding >15% AND velocity not rising strongly
        # Catches 2020-2021: M2 growth driven by Fed balance sheet expansion, not organic activity
        # Note: If velocity is rising strongly (>2%), it's QE-driven expansion, not hoarding
        elif m2_change > 12.0 and fed_balance_sheet_change > 15.0 and velocity_change < 2.0:
            return ("hoarding", "qe_driven_hoarding")
        # Post-QE hoarding: M2 >12% AND velocity recovery weak (<4% YoY) AND Fed BS was recently expanding
        # Catches 2021: M2 still elevated from QE, velocity recovering but still depressed
        elif m2_change > 12.0 and velocity_change < 4.0 and fed_balance_sheet_change > 5.0:
            return ("hoarding", "post_qe_hoarding")
        # Crisis hoarding: M2 growing >15% AND velocity falling <-2% (even without Fed BS data)
        elif m2_change > 15.0 and velocity_change < -2.0:
            return ("hoarding", "crisis_hoarding")
        # Strong hoarding: M2 growing >12% AND velocity falling <-1% (significant hoarding)
        elif m2_change > 12.0 and velocity_change < -1.0:
            return ("hoarding", "strong_hoarding")
        # Extended hoarding: M2 >10% AND velocity recovery is weak (<2% YoY)
        # Catches periods where M2 still elevated but velocity hasn't fully recovered
        elif m2_change > 10.0 and velocity_change < 2.0:
            return ("hoarding", "extended_hoarding")
        # QE-driven recovery: M2 elevated (>8%) AND velocity recovering BUT Fed BS still expanding (>10%)
        # This is NOT true expansion - it's QE-driven, Fed is still pumping liquidity
        # Even though velocity is recovering, the growth is artificial, not organic
        elif m2_change > 8.0 and velocity_change > 2.0 and fed_balance_sheet_change > 10.0:
            return ("hoarding", "qe_driven_recovery")
        # Moderate hoarding: M2 growing >10% BUT velocity falling <-0.5%
        elif m2_change > 10.0 and velocity_change < -0.5:
            return ("hoarding", "moderate_hoarding")
        # Weak hoarding: M2 5-10% (normal growth) BUT velocity declining <-1% (but not severely)
        # Catches periods where M2 is growing normally but velocity is declining (hoarding behavior)
        # NOTE: If velocity is collapsing severely (<-8%), this is CONTRACTION, not hoarding
        # The Fed may be trying to stimulate but the economy is still contracting (e.g., 2008 GFC)
        elif m2_change >= 5.0 and m2_change <= 10.0 and velocity_change < -1.0 and velocity_change >= -8.0:
            return ("hoarding", "weak_hoarding")
        
        # === EXPANSION (Pro-cyclical: M2↑ AND Velocity↑, NOT QE-driven) ===
        # CRITICAL: All expansion checks must verify Fed BS is not expanding rapidly
        # If Fed BS is expanding >10%, money growth is QE-driven, not organic expansion
        # 
        # True expansion: M2 growing >10% AND velocity rising >4% AND NOT QE-driven
        # Note: Requires both high M2 growth AND strong velocity recovery (>4%) AND Fed BS not expanding rapidly
        # This distinguishes organic economic expansion from QE-driven M2 growth
        if m2_change > 10.0 and velocity_change > 4.0 and fed_balance_sheet_change < 10.0:
            return ("expansion", "true_expansion")
        # Moderate expansion: M2 growing >8% AND velocity rising >2% AND Fed BS not expanding
        # If Fed BS is still expanding >10%, this is QE-driven, should be hoarding
        elif m2_change > 8.0 and velocity_change > 2.0 and fed_balance_sheet_change < 10.0:
            return ("expansion", "moderate_expansion")
        # Normal expansion: M2 growing >5% AND velocity rising >1% AND Fed BS not expanding
        elif m2_change > 5.0 and velocity_change > 1.0 and fed_balance_sheet_change < 10.0:
            return ("expansion", "normal_expansion")
        # Weak expansion: M2 growing >5% AND velocity stable/rising slightly AND Fed BS not expanding
        elif m2_change > 5.0 and velocity_change > 0.5 and fed_balance_sheet_change < 10.0:
            return ("expansion", "weak_expansion")
        # Normal expansion: M2 5-10% (normal growth) AND velocity rising >1% AND Fed BS stable
        # Catches healthy economic expansion with normal M2 growth and rising velocity
        elif m2_change >= 5.0 and m2_change <= 10.0 and velocity_change > 1.0 and fed_balance_sheet_change < 10.0:
            return ("expansion", "normal_expansion_range")
        
        # === CONTRACTION/RECESSION (Both M2↓ AND Velocity↓, OR severe velocity collapse) ===
        # Priority: Check contraction BEFORE tight money when velocity is declining
        # 
        # Historical note: In modern times (post-2008), M2 rarely goes negative due to Fed QE,
        # but velocity can decline significantly during recessions (e.g., 2008-2009: M2 +3-5%, Velocity -14%)
        # 
        # CRITICAL: Severe velocity collapse (<-8%) is RECESSION even if M2 is growing
        # This catches periods like 2008 GFC where Fed is trying to stimulate (M2 +5%)
        # but the economy is still contracting severely (Velocity -14%)
        # 
        # Severe recession: Velocity collapsing severely (<-8%) regardless of M2 growth
        # This is a recession with Fed trying to stimulate but failing
        if velocity_change < -8.0:
            return ("contraction", "severe_recession")
        # Strong contraction: Both M2 and Velocity falling significantly (recession)
        if m2_change < 0 and velocity_change < -1.0:
            return ("contraction", "strong_contraction")
        # Moderate contraction: M2 growing slowly (<4% - below Fed normal range) AND velocity falling <-1% (recessionary conditions)
        # Catches periods like 2008-2009 where M2 grew slowly (3-5%) but velocity declined significantly (-14%)
        # Updated threshold: <4% (below Fed's historical normal range of 5-9%) instead of <3%
        elif m2_change < 4.0 and velocity_change < -1.0:
            return ("contraction", "moderate_contraction")
        # Weak contraction: M2 growing slowly (<5%) AND velocity falling <-2% (recessionary conditions)
        # Catches recessions where Fed prevents M2 from going negative but velocity still declines significantly
        # Example: 2008-2009 where M2 might be 3-5% but velocity declined -14% YoY
        elif m2_change < 5.0 and velocity_change < -2.0:
            return ("contraction", "weak_contraction")
        # Extended contraction: M2 growing slowly (<4% - below Fed normal range) AND velocity falling <-0.5% (weak economy)
        # Catches periods of economic weakness even with mild velocity decline
        # Updated threshold: <4% (below Fed's historical normal range of 5-9%) instead of <2%
        elif m2_change < 4.0 and velocity_change < -0.5:
            return ("contraction", "extended_contraction")
        # Weak contraction: M2 4-5% (below normal range) AND velocity declining <-0.5%
        # Catches periods of economic weakness where M2 is below normal range and velocity is declining
        elif m2_change >= 4.0 and m2_change < 5.0 and velocity_change < -0.5:
            return ("contraction", "weak_contraction_range")
        
        # === NORMALIZATION (M2 positive but slow, V rising strongly, Fed BS stable/contracting) ===
        # This is a RECOVERY/NORMALIZATION regime, not tight money
        # When M2 is positive (even if slow) and velocity is rising strongly (>3%),
        # this indicates the economy is normalizing, not being restricted
        # 
        # Normalization: M2 positive (0-4%) AND velocity rising strongly (>3%)
        # This is recovery from QE/hoarding, money circulation is normalizing
        if m2_change >= 0 and m2_change < 4.0 and velocity_change > 3.0:
            return ("expansion", "normalization")
        
        # === TIGHT MONEY (M2↓ OR very slow growth, Velocity↑, Fed BS contracting) ===
        # QT (Quantitative Tightening): M2 slowing AND Fed BS contracting <-5% (e.g., 2022)
        # Catches periods where Fed is reducing balance sheet (QT) and M2 growth is slowing
        # Note: Only triggers if velocity is RISING (not declining), to distinguish from contraction
        if m2_change < 2.0 and fed_balance_sheet_change < -5.0 and velocity_change > 1.0:
            return ("tight_money", "quantitative_tightening")
        # Strong tight money: M2 contracting (<0%) AND velocity rising >2% (restrictive policy)
        elif m2_change < 0 and velocity_change > 2.0:
            return ("tight_money", "strong_tight_money")
        # Moderate tight money: M2 contracting or near-zero (<2%) AND velocity rising (restrictive)
        # More restrictive threshold - only trigger when M2 is very slow or negative
        elif m2_change < 2.0 and velocity_change > 1.5:
            return ("tight_money", "moderate_tight_money")
        # Weak tight money: M2 growing very slowly (<3%) AND velocity rising >1% (slightly restrictive)
        # More restrictive threshold to avoid catching recovery periods
        elif m2_change < 3.0 and velocity_change > 1.0:
            return ("tight_money", "weak_tight_money")
        
        # === NEUTRAL (Transitional periods, normal growth) ===
        # Normal growth: M2 4-5% (borderline, below normal but not restrictive) AND velocity stable (-0.5% to +0.5%)
        # Or M2 5-9% (Fed normal range) with stable velocity
        # Updated: M2 4-5% is now borderline (below normal but not yet restrictive), 5-9% is normal range
        else:
            return ("neutral", "neutral")

    def _calculate_divergence(self, m2_series: pd.Series, velocity_series: pd.Series, window: int = 12) -> pd.Series:
        """Calculate rolling correlation between M2 and Velocity to detect divergences."""
        if len(m2_series) < window or len(velocity_series) < window:
            return pd.Series(dtype=float, index=m2_series.index)
        
        # Create DataFrame for easier correlation calculation
        df = pd.DataFrame({
            'm2': m2_series,
            'velocity': velocity_series
        })
        
        # Calculate rolling correlation using rolling window
        correlation = df['m2'].rolling(window=window).corr(df['velocity'])
        
        # Handle case where correlation returns Series with MultiIndex
        if isinstance(correlation.index, pd.MultiIndex):
            # Extract correlation values for 'm2' vs 'velocity'
            correlation = correlation.xs('m2', level=0) if 'm2' in correlation.index.get_level_values(0) else pd.Series(dtype=float, index=df.index)
        
        # If correlation calculation failed, use a simpler approach
        if correlation.empty or correlation.isna().all():
            # Calculate rolling correlation manually
            correlation = df.rolling(window=window).corr().loc[(slice(None), 'm2'), 'velocity'].droplevel(1)
            correlation = correlation.reindex(df.index)
        
        # Divergence is inverse of correlation (negative correlation = divergence)
        divergence = -correlation.fillna(0)
        return divergence

    def _generate_enhanced_m2_velocity_chart_data(
        self, m2_df: pd.DataFrame, m2v_df: pd.DataFrame, fed_assets_df: pd.DataFrame,
        cpi_df: pd.DataFrame = None, real_gdp_df: pd.DataFrame = None
    ) -> tuple[List[ChartDataPoint], List[ChartDataPoint]]:
        """Generate enhanced M2 and Velocity chart data with GDP proxy, Real GDP, inflation-adjusted M2, regimes, and divergence."""
        # Merge M2 and Velocity data
        # Normalize timestamps to ensure consistent precision before merging
        m2_sorted = self._normalize_timestamp(m2_df).sort_values("timestamp").copy()
        # M2SL from FRED is in billions, convert to trillions for display
        m2_sorted["m2_trillions"] = m2_sorted["value"] / 1000
        
        m2v_sorted = self._normalize_timestamp(m2v_df).sort_values("timestamp").copy()
        m2v_sorted = m2v_sorted.rename(columns={"value": "velocity"})
        
        # Prepare Fed balance sheet data (WALCL is in millions, convert to trillions)
        # Handle case where Fed balance sheet data might be missing
        if not fed_assets_df.empty:
            fed_assets_sorted = self._normalize_timestamp(fed_assets_df).sort_values("timestamp").copy()
            fed_assets_sorted["fed_assets_trillions"] = fed_assets_sorted["value"] / 1_000_000
        else:
            # Create empty dataframe with same structure if Fed data is missing
            fed_assets_sorted = pd.DataFrame(columns=["timestamp", "fed_assets_trillions"])
            logger.warning("Fed balance sheet data (WALCL) is empty - regime classification will use M2/Velocity only")
        
        # Merge on timestamp (nearest match)
        merged = pd.merge_asof(
            m2_sorted[["timestamp", "m2_trillions"]],
            m2v_sorted[["timestamp", "velocity"]],
            on="timestamp",
            direction="nearest",
        )
        
        # Merge Fed balance sheet data (if available)
        if not fed_assets_sorted.empty:
            merged = pd.merge_asof(
                merged,
                fed_assets_sorted[["timestamp", "fed_assets_trillions"]],
                on="timestamp",
                direction="nearest",
            )
        else:
            # Add empty column if Fed data is missing
            merged["fed_assets_trillions"] = np.nan
        
        # Calculate GDP proxy (M2 × Velocity, in trillions)
        # Note: Velocity is a ratio, so GDP proxy will be in trillions
        merged["gdp_proxy"] = merged["m2_trillions"] * merged["velocity"]
        
        # Merge Real GDP data (GDPC1 is in billions of chained 2017 dollars, convert to trillions)
        if real_gdp_df is not None and not real_gdp_df.empty:
            real_gdp_sorted = self._normalize_timestamp(real_gdp_df).sort_values("timestamp").copy()
            real_gdp_sorted["real_gdp_trillions"] = real_gdp_sorted["value"] / 1000
            merged = pd.merge_asof(
                merged,
                real_gdp_sorted[["timestamp", "real_gdp_trillions"]],
                on="timestamp",
                direction="nearest",
            )
        else:
            merged["real_gdp_trillions"] = np.nan
        
        # Merge CPI data and calculate inflation-adjusted M2
        # Inflation-adjusted M2 = M2 / (CPI / CPI_base) where CPI_base is the first CPI value
        if cpi_df is not None and not cpi_df.empty:
            cpi_sorted = self._normalize_timestamp(cpi_df).sort_values("timestamp").copy()
            # Get base CPI (first value) for normalization
            if not cpi_sorted.empty:
                cpi_base = cpi_sorted["value"].iloc[0]
                # Merge CPI
                merged = pd.merge_asof(
                    merged,
                    cpi_sorted[["timestamp", "value"]].rename(columns={"value": "cpi"}),
                    on="timestamp",
                    direction="nearest",
                )
                # Calculate inflation-adjusted M2 (real M2 in base year dollars)
                # Formula: M2_real = M2_nominal / (CPI / CPI_base)
                merged["m2_real_trillions"] = merged["m2_trillions"] / (merged["cpi"] / cpi_base)
            else:
                merged["m2_real_trillions"] = np.nan
        else:
            merged["m2_real_trillions"] = np.nan
        
        # Calculate rolling changes for regime classification
        # Calculate YoY changes by finding value 1 year ago for each timestamp
        # This handles different data frequencies correctly
        
        merged["m2_change_pct"] = 0.0
        merged["velocity_change_pct"] = 0.0
        merged["fed_balance_sheet_change_pct"] = 0.0
        
        for idx, row in merged.iterrows():
            current_date = row["timestamp"]
            one_year_ago = current_date - pd.Timedelta(days=365)
            
            # Find M2 value 1 year ago (nearest match)
            m2_past = merged[merged["timestamp"] <= one_year_ago]
            if not m2_past.empty and not pd.isna(row["m2_trillions"]):
                m2_past_value = m2_past["m2_trillions"].iloc[-1]
                if not pd.isna(m2_past_value) and m2_past_value != 0:
                    merged.at[idx, "m2_change_pct"] = ((row["m2_trillions"] / m2_past_value) - 1) * 100
            
            # Find Velocity value 1 year ago (nearest match)
            velocity_past = merged[merged["timestamp"] <= one_year_ago]
            if not velocity_past.empty and not pd.isna(row["velocity"]):
                velocity_past_value = velocity_past["velocity"].iloc[-1]
                if not pd.isna(velocity_past_value) and velocity_past_value != 0:
                    merged.at[idx, "velocity_change_pct"] = ((row["velocity"] / velocity_past_value) - 1) * 100
            
            # Find Fed balance sheet value 1 year ago (nearest match)
            fed_past = merged[merged["timestamp"] <= one_year_ago]
            if not fed_past.empty and not pd.isna(row["fed_assets_trillions"]):
                fed_past_value = fed_past["fed_assets_trillions"].iloc[-1]
                if not pd.isna(fed_past_value) and fed_past_value != 0:
                    merged.at[idx, "fed_balance_sheet_change_pct"] = ((row["fed_assets_trillions"] / fed_past_value) - 1) * 100
        
        # Classify regimes (now accounting for Fed balance sheet changes)
        # Returns tuple: (regime_type, subcategory)
        regime_results = merged.apply(
            lambda row: self._classify_regime(
                row["m2_change_pct"] if not pd.isna(row["m2_change_pct"]) else 0,
                row["velocity_change_pct"] if not pd.isna(row["velocity_change_pct"]) else 0,
                row["fed_balance_sheet_change_pct"] if not pd.isna(row["fed_balance_sheet_change_pct"]) else 0
            ),
            axis=1
        )
        merged["regime"] = regime_results.apply(lambda x: x[0] if isinstance(x, tuple) else x)
        merged["regime_subcategory"] = regime_results.apply(lambda x: x[1] if isinstance(x, tuple) else "neutral")
        
        # Calculate divergence: when M2 and Velocity move in opposite directions
        m2_pct = merged["m2_trillions"].pct_change(periods=1).fillna(0)
        velocity_pct = merged["velocity"].pct_change(periods=1).fillna(0)
        
        # Calculate rolling correlation manually
        window = 12
        correlation = pd.Series(index=merged.index, dtype=float)
        
        for i in range(window, len(merged)):
            m2_window = m2_pct.iloc[i-window:i]
            velocity_window = velocity_pct.iloc[i-window:i]
            if len(m2_window) > 1 and len(velocity_window) > 1:
                corr = m2_window.corr(velocity_window)
                correlation.iloc[i] = corr if not pd.isna(corr) else 0
        
        correlation = correlation.fillna(0)
        
        # Divergence is inverse of correlation (negative correlation = divergence)
        divergence = -correlation
        merged["divergence"] = divergence
        
        # Flag significant divergences (correlation < -0.5 means strong divergence)
        # Only flag when there's a strong negative correlation (opposite movements)
        # Make threshold stricter: require correlation < -0.6 for truly significant divergences
        merged["divergence_alert"] = correlation < -0.6
        
        # Get historical events and find nearest data points
        events = self._get_historical_events()
        event_dates = {}
        
        # For each event, find the nearest data point (within 30 days)
        for event in events:
            # Convert event date to timezone-aware datetime (UTC) to match merged timestamps
            event_date = pd.to_datetime(event["date"]).tz_localize('UTC')
            # Find the closest data point to this event date
            time_diffs = (merged["timestamp"] - event_date).abs()
            closest_idx = time_diffs.idxmin()
            closest_date = merged.loc[closest_idx, "timestamp"]
            days_diff = abs((closest_date - event_date).days)
            
            # Only attach event if within 30 days
            if days_diff <= 30:
                date_str = closest_date.strftime("%Y-%m-%d")
                event_dates[date_str] = event
        
        # Define severity levels for color gradients
        # Severity: 0.0 (weak) to 1.0 (extreme)
        severity_map = {
            # Hoarding subcategories
            "qe_crisis_hoarding": 1.0,      # Extreme
            "crisis_hoarding": 1.0,          # Extreme
            "qe_driven_hoarding": 0.8,       # High
            "post_qe_hoarding": 0.8,         # High
            "strong_hoarding": 0.8,           # High
            "extended_hoarding": 0.5,         # Moderate
            "qe_driven_recovery": 0.5,        # Moderate - QE-driven, not organic
            "moderate_hoarding": 0.5,         # Moderate
            "weak_hoarding": 0.3,             # Low
            # Expansion subcategories
            "true_expansion": 0.9,            # Strong
            "moderate_expansion": 0.6,        # Moderate
            "normal_expansion": 0.4,          # Normal
            "normal_expansion_range": 0.4,    # Normal
            "normalization": 0.3,             # Recovery/normalization
            "weak_expansion": 0.2,            # Weak
            # Contraction subcategories
            "severe_recession": 1.0,          # Extreme - velocity collapse
            "strong_contraction": 1.0,        # Extreme
            "moderate_contraction": 0.8,      # High
            "weak_contraction": 0.5,          # Moderate
            "extended_contraction": 0.5,      # Moderate
            "weak_contraction_range": 0.3,   # Low
            # Tight Money subcategories
            "strong_tight_money": 0.9,        # Extreme
            "quantitative_tightening": 0.8,   # High
            "moderate_tight_money": 0.5,      # Moderate
            "weak_tight_money": 0.3,          # Low
            # Neutral
            "neutral": 0.0,                   # Neutral
        }
        
        # Generate chart data points
        m2_history = []
        m2_velocity_history = []
        
        for _, row in merged.iterrows():
            date_str = row["timestamp"].strftime("%Y-%m-%d")
            
            # Check if this date has a historical event
            event = event_dates.get(date_str)
            
            regime_type = row["regime"]
            subcategory = row.get("regime_subcategory", "neutral")
            severity = severity_map.get(subcategory, 0.0)
            
            # M2 data point
            m2_point = ChartDataPoint(
                date=date_str,
                timestamp=row["timestamp"],
                values={
                    "m2_trillions": row["m2_trillions"] if not pd.isna(row["m2_trillions"]) else None,
                    "real_gdp_trillions": row["real_gdp_trillions"] if not pd.isna(row["real_gdp_trillions"]) else None,
                    "m2_real_trillions": row["m2_real_trillions"] if not pd.isna(row["m2_real_trillions"]) else None,
                },
                metadata={
                    "gdp_proxy": row["gdp_proxy"] if not pd.isna(row["gdp_proxy"]) else None,
                    "regime": regime_type,
                    "regime_subcategory": subcategory,
                    "regime_severity": severity,
                    "divergence": float(row["divergence"]) if not pd.isna(row["divergence"]) else None,
                    "divergence_alert": bool(row["divergence_alert"]) if not pd.isna(row["divergence_alert"]) else False,
                    "event": event,
                }
            )
            m2_history.append(m2_point)
            
            # Velocity data point (same metadata)
            velocity_point = ChartDataPoint(
                date=date_str,
                timestamp=row["timestamp"],
                values={"velocity": row["velocity"] if not pd.isna(row["velocity"]) else None},
                metadata={
                    "gdp_proxy": row["gdp_proxy"] if not pd.isna(row["gdp_proxy"]) else None,
                    "regime": regime_type,
                    "regime_subcategory": subcategory,
                    "regime_severity": severity,
                    "divergence": float(row["divergence"]) if not pd.isna(row["divergence"]) else None,
                    "divergence_alert": bool(row["divergence_alert"]) if not pd.isna(row["divergence_alert"]) else False,
                    "event": event,
                }
            )
            m2_velocity_history.append(velocity_point)
        
        return m2_history, m2_velocity_history

    def _generate_net_liquidity_chart_data(
        self,
        fed_assets_df: pd.DataFrame,
        tga_df: pd.DataFrame,
        rrp_df: pd.DataFrame,
    ) -> List[ChartDataPoint]:
        """Generate Net Liquidity chart data (legacy method, kept for compatibility)."""
        return self._generate_enhanced_net_liquidity_chart_data(
            fed_assets_df, tga_df, rrp_df, [], None
        )
    
    def _generate_enhanced_net_liquidity_chart_data(
        self,
        fed_assets_df: pd.DataFrame,
        tga_df: pd.DataFrame,
        rrp_df: pd.DataFrame,
        m2_history: List[ChartDataPoint],
        spy_df: Optional[pd.DataFrame],
    ) -> List[ChartDataPoint]:
        """Generate enhanced Net Liquidity chart data with regime classification, divergence, and events."""
        if fed_assets_df.empty or tga_df.empty or rrp_df.empty:
            return []
        
        # Rename value columns before merging (merge_asof doesn't support suffixes)
        # Normalize timestamps to ensure consistent precision
        fed_assets_renamed = self._normalize_timestamp(fed_assets_df).sort_values("timestamp").copy()
        fed_assets_renamed = fed_assets_renamed.rename(columns={"value": "value_assets"})
        
        tga_renamed = self._normalize_timestamp(tga_df).sort_values("timestamp").copy()
        tga_renamed = tga_renamed.rename(columns={"value": "value_tga"})
        
        rrp_renamed = self._normalize_timestamp(rrp_df).sort_values("timestamp").copy()
        rrp_renamed = rrp_renamed.rename(columns={"value": "value_rrp"})
        
        # Merge step by step
        merged = pd.merge_asof(
            fed_assets_renamed[["timestamp", "value_assets"]],
            tga_renamed[["timestamp", "value_tga"]],
            on="timestamp",
            direction="nearest",
        )
        merged = pd.merge_asof(
            merged,
            rrp_renamed[["timestamp", "value_rrp"]],
            on="timestamp",
            direction="nearest",
        )
        
        # Note: WALCL and WDTGAL are in millions, RRPONTSYD is in billions
        # Convert WALCL and TGA from millions to billions, RRP is already in billions
        merged["value_assets_billions"] = merged["value_assets"] / 1000
        merged["value_tga_billions"] = merged["value_tga"] / 1000
        merged["value_rrp_billions"] = merged["value_rrp"]  # Already in billions
        
        merged["net_liquidity"] = (
            merged["value_assets_billions"] - merged["value_tga_billions"] - merged["value_rrp_billions"]
        )
        
        # Filter out NaN values
        merged = merged[merged["net_liquidity"].notna()].copy()
        
        # Merge with SPY data if available
        if spy_df is not None and not spy_df.empty:
            # Normalize SPY timestamps (yfinance returns timezone-naive, normalize will handle it)
            spy_sorted = self._normalize_timestamp(spy_df).sort_values("timestamp").copy()
            spy_sorted = spy_sorted.rename(columns={"value": "spy_price"})
            
            # Ensure merged timestamp is normalized
            merged = self._normalize_timestamp(merged)
            
            merged = pd.merge_asof(
                merged,
                spy_sorted[["timestamp", "spy_price"]],
                on="timestamp",
                direction="nearest",
            )
        else:
            merged["spy_price"] = None
        
        # Create a map of M2 history data by date for regime lookup
        m2_regime_map = {}
        for point in m2_history:
            date_str = point.date
            m2_regime_map[date_str] = {
                "regime": point.metadata.get("regime", "neutral"),
                "regime_subcategory": point.metadata.get("regime_subcategory", "neutral"),
                "regime_severity": point.metadata.get("regime_severity", 0.0),
            }
        
        # Calculate rolling correlation between net liquidity and S&P 500
        # Divergence: negative correlation means they're moving in opposite directions
        window = 12  # 12-week rolling window
        correlation = pd.Series(index=merged.index, dtype=float)
        
        # Calculate percentage changes for correlation
        net_liq_pct = merged["net_liquidity"].pct_change(periods=1).fillna(0)
        spy_pct = merged["spy_price"].pct_change(periods=1).fillna(0) if "spy_price" in merged.columns else pd.Series(dtype=float, index=merged.index)
        
        for i in range(window, len(merged)):
            net_liq_window = net_liq_pct.iloc[i-window:i]
            spy_window = spy_pct.iloc[i-window:i] if not spy_pct.empty else pd.Series(dtype=float)
            
            if len(net_liq_window) > 1 and len(spy_window) > 1 and not spy_window.isna().all():
                corr = net_liq_window.corr(spy_window)
                correlation.iloc[i] = corr if not pd.isna(corr) else 0
            else:
                correlation.iloc[i] = 0
        
        correlation = correlation.fillna(0)
        merged["correlation"] = correlation
        
        # Divergence is inverse of correlation (negative correlation = divergence)
        merged["divergence"] = -correlation
        
        # Flag significant divergences (correlation < -0.5 means strong divergence)
        merged["divergence_alert"] = correlation < -0.6
        
        # Get historical events and find nearest data points
        events = self._get_historical_events()
        event_dates = {}
        
        for event in events:
            event_date = pd.to_datetime(event["date"]).tz_localize('UTC')
            time_diffs = (merged["timestamp"] - event_date).abs()
            closest_idx = time_diffs.idxmin()
            closest_date = merged.loc[closest_idx, "timestamp"]
            days_diff = abs((closest_date - event_date).days)
            
            if days_diff <= 30:
                date_str = closest_date.strftime("%Y-%m-%d")
                event_dates[date_str] = event
        
        # Generate chart data points
        chart_data = []
        for _, row in merged.iterrows():
            date_str = row["timestamp"].strftime("%Y-%m-%d")
            
            # Get regime from M2 history if available
            regime_info = m2_regime_map.get(date_str, {
                "regime": "neutral",
                "regime_subcategory": "neutral",
                "regime_severity": 0.0,
            })
            
            point = ChartDataPoint(
                date=date_str,
                timestamp=row["timestamp"],
                values={
                    "net_liquidity": row["net_liquidity"],
                    "spy_price": row.get("spy_price"),
                    # Add component values (in billions for consistency)
                    # WALCL and TGA are in millions, convert to billions; RRP is already in billions
                    "fed_balance_sheet": row["value_assets"] / 1000 if not pd.isna(row["value_assets"]) else None,
                    "tga": row["value_tga"] / 1000 if not pd.isna(row["value_tga"]) else None,
                    "rrp": row["value_rrp"] if not pd.isna(row["value_rrp"]) else None,  # Already in billions
                },
                metadata={
                    "regime": regime_info["regime"],
                    "regime_subcategory": regime_info["regime_subcategory"],
                    "regime_severity": regime_info["regime_severity"],
                    "correlation": float(row["correlation"]) if not pd.isna(row["correlation"]) else None,
                    "divergence": float(row["divergence"]) if not pd.isna(row["divergence"]) else None,
                    "divergence_alert": bool(row["divergence_alert"]) if not pd.isna(row["divergence_alert"]) else False,
                    "event": event_dates.get(date_str),
                },
            )
            chart_data.append(point)
        
        return chart_data

    def _generate_multiplier_chart_data(
        self, m2_df: pd.DataFrame, monetary_base_df: pd.DataFrame
    ) -> List[ChartDataPoint]:
        """Generate Money Multiplier chart data (legacy method, kept for compatibility)."""
        return self._generate_enhanced_multiplier_chart_data(m2_df, monetary_base_df, [])
    
    def _generate_enhanced_multiplier_chart_data(
        self, m2_df: pd.DataFrame, monetary_base_df: pd.DataFrame, m2_history: List[ChartDataPoint], cpi_df: pd.DataFrame = None
    ) -> List[ChartDataPoint]:
        """Generate enhanced Money Multiplier chart data with regime classification and events."""
        if m2_df.empty or monetary_base_df.empty:
            return []
        
        merged = pd.merge_asof(
            m2_df.sort_values("timestamp"),
            monetary_base_df.sort_values("timestamp"),
            on="timestamp",
            direction="nearest",
            suffixes=("_m2", "_base"),
        )
        
        # M2SL should be in billions, BOGMBASE should be in millions
        # If multiplier >100, M2 is likely stored in millions in DB (need to convert)
        # Expected multiplier range: 3-5 (historically 2.5-4.2)
        # Test with first value to detect unit issue
        if len(merged) > 0:
            test_m2 = merged["value_m2"].iloc[0]
            test_base = merged["value_base"].iloc[0]
            test_multiplier_as_billions = test_m2 / (test_base / 1000)
            
            if test_multiplier_as_billions > 100:
                # M2 is stored in millions in database, convert to billions
                logger.warning(f"M2SL appears to be in millions (test multiplier: {test_multiplier_as_billions:.2f}). Converting to billions.")
                merged["multiplier"] = (merged["value_m2"] / 1000) / (merged["value_base"] / 1000)
            else:
                # M2 is in billions, Base is in millions - convert base to billions
                merged["multiplier"] = merged["value_m2"] / (merged["value_base"] / 1000)
        else:
            merged["multiplier"] = None
        merged = merged[merged["multiplier"].notna()].copy()
        
        if merged.empty:
            return []
        
        # Create a map of M2 history data by date for regime lookup
        m2_regime_map = {}
        for point in m2_history:
            date_str = point.date
            m2_regime_map[date_str] = {
                "regime": point.metadata.get("regime", "neutral"),
                "regime_subcategory": point.metadata.get("regime_subcategory", "neutral"),
                "regime_severity": point.metadata.get("regime_severity", 0.0),
            }
        
        # Get historical events and find nearest data points
        events = self._get_historical_events()
        event_dates = {}
        
        for event in events:
            event_date = pd.to_datetime(event["date"]).tz_localize('UTC')
            time_diffs = (merged["timestamp"] - event_date).abs()
            closest_idx = time_diffs.idxmin()
            closest_date = merged.loc[closest_idx, "timestamp"]
            days_diff = abs((closest_date - event_date).days)
            
            if days_diff <= 30:
                date_str = closest_date.strftime("%Y-%m-%d")
                event_dates[date_str] = event
        
        # Calculate liquidity impulse if CPI data is available
        liquidity_impulse_map = {}
        if cpi_df is not None and not cpi_df.empty:
            # Normalize timestamps before merging
            merged_normalized = self._normalize_timestamp(merged).sort_values("timestamp")
            cpi_normalized = self._normalize_timestamp(cpi_df).sort_values("timestamp")
            
            # Merge CPI data with merged data for liquidity impulse calculation
            merged_with_cpi = pd.merge_asof(
                merged_normalized,
                cpi_normalized,
                on="timestamp",
                direction="nearest",
                suffixes=("", "_cpi"),
            )
            
            # Calculate M2 YoY % and CPI YoY % for each point
            for idx, row in merged_with_cpi.iterrows():
                if idx < 12:  # Need at least 12 months of history
                    continue
                
                date_str = row["timestamp"].strftime("%Y-%m-%d")
                
                # Get M2 value 12 months ago
                year_ago_idx = merged_with_cpi.index[max(0, idx - 12)]
                year_ago_row = merged_with_cpi.loc[year_ago_idx]
                
                # Calculate M2 YoY %
                if pd.notna(row["value_m2"]) and pd.notna(year_ago_row["value_m2"]) and year_ago_row["value_m2"] != 0:
                    m2_yoy = ((row["value_m2"] - year_ago_row["value_m2"]) / year_ago_row["value_m2"]) * 100
                else:
                    m2_yoy = None
                
                # Calculate CPI YoY %
                if pd.notna(row.get("value")) and pd.notna(year_ago_row.get("value")) and year_ago_row.get("value", 0) != 0:
                    cpi_yoy = ((row["value"] - year_ago_row["value"]) / year_ago_row["value"]) * 100
                else:
                    cpi_yoy = None
                
                # Calculate liquidity impulse
                if m2_yoy is not None and cpi_yoy is not None:
                    liquidity_impulse_map[date_str] = m2_yoy - cpi_yoy
                else:
                    liquidity_impulse_map[date_str] = None
        
        chart_data = []
        for _, row in merged.iterrows():
            date_str = row["timestamp"].strftime("%Y-%m-%d")
            
            # Get regime from M2 history if available
            regime_info = m2_regime_map.get(date_str, {
                "regime": "neutral",
                "regime_subcategory": "neutral",
                "regime_severity": 0.0,
            })
            
            # Get liquidity impulse if calculated
            liquidity_impulse = liquidity_impulse_map.get(date_str)
            
            values = {"multiplier": row["multiplier"]}
            if liquidity_impulse is not None:
                values["liquidity_impulse"] = liquidity_impulse
            
            point = ChartDataPoint(
                date=date_str,
                timestamp=row["timestamp"],
                values=values,
                metadata={
                    "regime": regime_info["regime"],
                    "regime_subcategory": regime_info["regime_subcategory"],
                    "regime_severity": regime_info["regime_severity"],
                    "event": event_dates.get(date_str),
                },
            )
            chart_data.append(point)
        return chart_data

    def _generate_fed_funds_chart_data(self, fedfunds_df: pd.DataFrame) -> List[ChartDataPoint]:
        """Generate Fed Funds Rate chart data."""
        chart_data = []
        for _, row in fedfunds_df.iterrows():
            point = ChartDataPoint(
                date=row["timestamp"].strftime("%Y-%m-%d"),
                timestamp=row["timestamp"],
                values={"fed_funds_rate": row["value"]},
            )
            chart_data.append(point)
        return chart_data

    def _generate_spy_chart_data(self, spy_df: pd.DataFrame) -> List[ChartDataPoint]:
        """Generate SPY chart data."""
        chart_data = []
        for _, row in spy_df.iterrows():
            point = ChartDataPoint(
                date=row["timestamp"].strftime("%Y-%m-%d"),
                timestamp=row["timestamp"],
                values={"spy_price": row["value"]},
            )
            chart_data.append(point)
        return chart_data

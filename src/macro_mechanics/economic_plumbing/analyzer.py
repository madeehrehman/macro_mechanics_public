"""Analyzer for the Economic Plumbing Command Center.

Orchestrates all four modules and generates composite scores.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd
from loguru import logger

from macro_mechanics.config import DatabaseSettings

from .data_provider import EconomicPlumbingDataProvider, FRED_PLUMBING_SERIES
from .models import (
    AssetIntegrityMetrics,
    AssetIntegrityChartPoint,
    EconomicPlumbingAnalysis,
    InflationChartPoint,
    InflationMetrics,
    LaborTightnessChartPoint,
    LaborTightnessMetrics,
    LiquidityChartPoint,
    LiquidityMetrics,
    ProductivityMetrics,
    ProductivityChartPoint,
    ShockResistanceScore,
    SolvencyMetrics,
    SolvencyChartPoint,
)

# Historical average Tobin's Q calculated from FRED data (1952-2024)
# This is computed from actual historical data, not assumed
HISTORICAL_AVG_TOBINS_Q = 0.85  # Will be calculated dynamically if data available


class EconomicPlumbingAnalyzer:
    """Analyzes economic plumbing indicators and generates the Command Center data."""

    def __init__(self, database_settings: DatabaseSettings):
        self.database_settings = database_settings
        self.data_provider = EconomicPlumbingDataProvider(database_settings)

    def analyze(self) -> EconomicPlumbingAnalysis:
        """
        Run full economic plumbing analysis with parallel module processing.

        Returns:
            EconomicPlumbingAnalysis with all four modules and shock resistance score
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        now = datetime.now(timezone.utc)
        analysis = EconomicPlumbingAnalysis(as_of=now)

        # OPTIMIZED: Run independent modules in parallel for faster execution
        logger.info("Starting parallel analysis of all modules...")
        solvency_data = None
        productivity_data = None
        asset_data = None
        liquidity_result = None
        inflation_result = None
        labor_tightness_result = None

        with ThreadPoolExecutor(max_workers=6) as executor:
            # Submit all module analyses in parallel
            futures = {
                executor.submit(self._analyze_solvency): "solvency",
                executor.submit(self._analyze_productivity): "productivity",
                executor.submit(self._analyze_asset_integrity): "asset_integrity",
                executor.submit(self._analyze_liquidity): "liquidity",
                executor.submit(self._analyze_inflation): "inflation",
                executor.submit(self._analyze_labor_tightness): "labor_tightness",
            }
            
            # Collect results as they complete
            for future in as_completed(futures):
                module_name = futures[future]
                try:
                    result = future.result()
                    if module_name == "solvency":
                        solvency_data = result
                        if solvency_data:
                            analysis.solvency = solvency_data[-1] if solvency_data else None
                            analysis.solvency_history = solvency_data
                        logger.info(f"✓ Solvency analysis complete: {len(solvency_data) if solvency_data else 0} points")
                    elif module_name == "productivity":
                        productivity_data = result
                        if productivity_data:
                            analysis.productivity = productivity_data[-1] if productivity_data else None
                            analysis.productivity_history = productivity_data
                        logger.info(f"✓ Productivity analysis complete: {len(productivity_data) if productivity_data else 0} points")
                    elif module_name == "asset_integrity":
                        asset_data = result
                        if asset_data:
                            analysis.asset_integrity = asset_data[-1] if asset_data else None
                            analysis.asset_integrity_history = asset_data
                        logger.info(f"✓ Asset integrity analysis complete: {len(asset_data) if asset_data else 0} points")
                    elif module_name == "liquidity":
                        liquidity_result = result
                        if liquidity_result:
                            liquidity_current, liquidity_history = liquidity_result
                            analysis.liquidity = liquidity_current
                            analysis.liquidity_history = liquidity_history
                        logger.info(f"✓ Liquidity analysis complete: {len(liquidity_history) if liquidity_result and liquidity_result[1] else 0} points")
                    elif module_name == "inflation":
                        inflation_result = result
                        if inflation_result:
                            inflation_current, inflation_history = inflation_result
                            analysis.inflation = inflation_current
                            analysis.inflation_history = inflation_history
                        logger.info(f"Inflation analysis complete: {len(inflation_result[1]) if inflation_result and inflation_result[1] else 0} points")
                    elif module_name == "labor_tightness":
                        labor_tightness_result = result
                        if labor_tightness_result:
                            lt_current, lt_history = labor_tightness_result
                            analysis.labor_tightness = lt_current
                            analysis.labor_tightness_history = lt_history
                        logger.info(f"Labor tightness analysis complete: {len(labor_tightness_result[1]) if labor_tightness_result and labor_tightness_result[1] else 0} points")
                except Exception as e:
                    logger.error(f"Error in {module_name} analysis: {e}", exc_info=True)

        # 5. Calculate historical average Tobin's Q for asset integrity metrics
        historical_avg_q = self.calculate_historical_avg_tobins_q()
        
        # Update asset integrity metrics with calculated historical average
        if analysis.asset_integrity:
            # Store historical average in metadata for use in vs_historical_avg_pct calculation
            analysis.metadata["historical_avg_tobins_q"] = historical_avg_q
        
        # 6. Calculate Shock Resistance Score (depends on solvency)
        logger.info("Calculating Shock Resistance Score...")
        analysis.shock_resistance = self._calculate_shock_resistance(
            solvency=analysis.solvency,
            solvency_history=solvency_data,
        )

        # 7. Add metadata
        analysis.metadata = {
            "solvency_data_points": len(solvency_data) if solvency_data else 0,
            "productivity_data_points": len(productivity_data) if productivity_data else 0,
            "asset_integrity_data_points": len(asset_data) if asset_data else 0,
            "liquidity_data_points": len(liquidity_history) if liquidity_result and liquidity_result[1] else 0,
            "inflation_data_points": len(inflation_result[1]) if inflation_result and inflation_result[1] else 0,
            "labor_tightness_data_points": len(labor_tightness_result[1]) if labor_tightness_result and labor_tightness_result[1] else 0,
            "data_freshness": self.data_provider.check_data_freshness(),
        }

        return analysis

    def _analyze_solvency(self) -> List[SolvencyMetrics]:
        """Analyze household solvency metrics."""
        df = self.data_provider.get_solvency_data()
        if df.empty:
            return []

        history = []
        for _, row in df.iterrows():
            try:
                # Skip rows with NaN in critical fields
                if pd.isna(row.get("household_net_worth")) or pd.isna(row.get("household_debt")):
                    continue
                
                net_worth = float(row["household_net_worth"])
                debt = float(row["household_debt"])
                
                # Skip if values are invalid (NaN or inf)
                if np.isnan(net_worth) or np.isnan(debt) or np.isinf(net_worth) or np.isinf(debt):
                    continue
                
                metrics = SolvencyMetrics(
                    timestamp=row["timestamp"].to_pydatetime(),
                    household_net_worth=net_worth,
                    household_debt=debt,
                    corporate_cash=float(row["corporate_cash"]) if pd.notna(row.get("corporate_cash")) else None,
                    fed_funds=float(row["fed_funds"]) if pd.notna(row.get("fed_funds")) else None,
                )
                history.append(metrics)
            except Exception as e:
                logger.debug(f"Skipping solvency row: {e}")
                continue

        logger.info(f"Generated {len(history)} solvency data points")
        return history

    def _analyze_productivity(self) -> List[ProductivityMetrics]:
        """Analyze productivity/labor metrics."""
        df = self.data_provider.get_productivity_data()
        if df.empty:
            return []

        history = []
        for _, row in df.iterrows():
            try:
                # Skip rows missing critical data
                if pd.isna(row.get("prime_age_lfpr")) or pd.isna(row.get("real_gdp")):
                    continue

                metrics = ProductivityMetrics(
                    timestamp=row["timestamp"].to_pydatetime(),
                    prime_age_participation=float(row.get("prime_age_lfpr", 0)),
                    overall_participation=float(row.get("overall_lfpr", 0)) if pd.notna(row.get("overall_lfpr")) else 62.5,
                    unemployment_rate=float(row.get("unemployment", 0)) if pd.notna(row.get("unemployment")) else 4.0,
                    real_gdp=float(row.get("real_gdp", 0)),
                    potential_gdp=float(row.get("potential_gdp", 0)) if pd.notna(row.get("potential_gdp")) else float(row.get("real_gdp", 0)),
                )
                history.append(metrics)
            except Exception as e:
                logger.debug(f"Skipping productivity row: {e}")
                continue

        logger.info(f"Generated {len(history)} productivity data points")
        return history

    def _analyze_asset_integrity(self) -> List[AssetIntegrityMetrics]:
        """Analyze asset integrity (Tobin's Q) metrics."""
        df = self.data_provider.get_asset_integrity_data()
        if df.empty:
            return []

        history = []
        for _, row in df.iterrows():
            try:
                if pd.isna(row.get("market_value")) or pd.isna(row.get("replacement_cost")):
                    continue

                metrics = AssetIntegrityMetrics(
                    timestamp=row["timestamp"].to_pydatetime(),
                    market_value_equities=float(row["market_value"]),
                    replacement_cost=float(row["replacement_cost"]),
                )
                history.append(metrics)
            except Exception as e:
                logger.debug(f"Skipping asset integrity row: {e}")
                continue

        logger.info(f"Generated {len(history)} asset integrity data points")
        return history
    
    def calculate_historical_avg_tobins_q(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> float:
        """
        Calculate historical average Tobin's Q from actual FRED data.
        
        Uses data from 1952 (earliest available) to specified end date.
        Default end date is 2024-12-31 to exclude recent extreme values.
        
        Returns:
            Historical average Tobin's Q ratio
        """
        if start_date is None:
            start_date = datetime(1952, 1, 1, tzinfo=timezone.utc)
        if end_date is None:
            end_date = datetime(2024, 12, 31, tzinfo=timezone.utc)
        
        df = self.data_provider.get_asset_integrity_data(start_date, end_date)
        if df.empty:
            logger.warning("No historical data available for Tobin's Q average calculation")
            return HISTORICAL_AVG_TOBINS_Q  # Fallback to documented value
        
        # Filter out invalid Q values (NaN, inf, or <= 0)
        valid_q = df["tobins_q"].replace([np.inf, -np.inf], np.nan).dropna()
        valid_q = valid_q[valid_q > 0]
        
        if len(valid_q) == 0:
            logger.warning("No valid Tobin's Q values found for average calculation")
            return HISTORICAL_AVG_TOBINS_Q
        
        historical_avg = float(valid_q.mean())
        logger.info(f"Calculated historical average Tobin's Q: {historical_avg:.3f} (from {len(valid_q)} data points, {start_date.date()} to {end_date.date()})")
        return historical_avg

    def _analyze_liquidity(self, ibkr_liquidity: Optional[dict] = None) -> Tuple[Optional[LiquidityMetrics], List]:
        """Analyze liquidity metrics with historical data.
        
        Args:
            ibkr_liquidity: Optional live IBKR liquidity data from LiquidityDataProvider
        
        Returns:
            Tuple of (current LiquidityMetrics, list of LiquidityChartPoint for history)
        """
        from macro_mechanics.economic_plumbing.models import LiquidityChartPoint
        
        now = datetime.now(timezone.utc)
        history = []
        
        # Fetch historical liquidity data
        df_liquidity = self.data_provider.get_liquidity_data()
        
        if not df_liquidity.empty:
            # Get latest values for current metrics
            latest = df_liquidity.iloc[-1]
            
            current = LiquidityMetrics(
                timestamp=now,
                net_liquidity=float(latest.get("net_liquidity", 0)) if pd.notna(latest.get("net_liquidity")) else None,
                fed_balance_sheet=float(latest.get("fed_balance_sheet", 0)) if pd.notna(latest.get("fed_balance_sheet")) else None,
                tga_balance=float(latest.get("tga", 0)) if pd.notna(latest.get("tga")) else None,
                reverse_repo=float(latest.get("reverse_repo", 0)) if pd.notna(latest.get("reverse_repo")) else None,
                m2=float(latest.get("m2", 0)) if pd.notna(latest.get("m2")) else None,
                m2_yoy_pct=float(latest.get("m2_yoy_pct", 0)) if pd.notna(latest.get("m2_yoy_pct")) else None,
                m2_velocity=float(latest.get("m2_velocity", 0)) if pd.notna(latest.get("m2_velocity")) else None,
                treasury_bid_ask_spread=ibkr_liquidity.get("avg_futures_spread_bps") if ibkr_liquidity else None,
            )
            
            # Build history for chart
            for _, row in df_liquidity.iterrows():
                try:
                    point = LiquidityChartPoint(
                        date=row["timestamp"].strftime("%Y-%m-%d"),
                        net_liquidity=float(row["net_liquidity"]) if pd.notna(row.get("net_liquidity")) else 0,
                        fed_balance_sheet=float(row["fed_balance_sheet"]) if pd.notna(row.get("fed_balance_sheet")) else 0,
                        tga=float(row["tga"]) if pd.notna(row.get("tga")) else 0,
                        reverse_repo=float(row["reverse_repo"]) if pd.notna(row.get("reverse_repo")) else 0,
                        m2=float(row["m2"]) if pd.notna(row.get("m2")) else None,
                        m2_yoy_pct=float(row["m2_yoy_pct"]) if pd.notna(row.get("m2_yoy_pct")) else None,
                        m2_velocity=float(row["m2_velocity"]) if pd.notna(row.get("m2_velocity")) else None,
                    )
                    history.append(point)
                except Exception as e:
                    logger.debug(f"Skipping liquidity row: {e}")
                    continue
            
            logger.info(f"Generated {len(history)} liquidity data points")
            return current, history
        
        # Fallback when no FRED data
        current = LiquidityMetrics(
            timestamp=now,
            treasury_bid_ask_spread=ibkr_liquidity.get("avg_futures_spread_bps") if ibkr_liquidity else None,
        )
        return current, history

    def _analyze_inflation(self) -> Tuple[Optional[InflationMetrics], List[InflationChartPoint]]:
        """Analyze inflation and inflation expectations (Tier 1 Modern Phillips Curve)."""
        df = self.data_provider.get_inflation_data()
        if df.empty:
            return None, []

        now = datetime.now(timezone.utc)
        latest = df.iloc[-1]

        current = InflationMetrics(
            timestamp=now,
            cpi_headline_yoy_pct=float(latest["cpi_headline_yoy_pct"]) if pd.notna(latest.get("cpi_headline_yoy_pct")) else None,
            cpi_core_yoy_pct=float(latest["cpi_core_yoy_pct"]) if pd.notna(latest.get("cpi_core_yoy_pct")) else None,
            inflation_expectations_10y=float(latest["inflation_expectations_10y"]) if pd.notna(latest.get("inflation_expectations_10y")) else None,
            inflation_expectations_mich=float(latest["inflation_expectations_mich"]) if pd.notna(latest.get("inflation_expectations_mich")) else None,
            inflation_expectations_5y=float(latest["inflation_expectations_5y"]) if pd.notna(latest.get("inflation_expectations_5y")) else None,
        )

        history = []
        for _, row in df.iterrows():
            try:
                point = InflationChartPoint(
                    date=row["timestamp"].strftime("%Y-%m-%d"),
                    cpi_headline_yoy_pct=round(float(row["cpi_headline_yoy_pct"]), 1) if pd.notna(row.get("cpi_headline_yoy_pct")) else None,
                    cpi_core_yoy_pct=round(float(row["cpi_core_yoy_pct"]), 1) if pd.notna(row.get("cpi_core_yoy_pct")) else None,
                    inflation_expectations_10y=round(float(row["inflation_expectations_10y"]), 2) if pd.notna(row.get("inflation_expectations_10y")) else None,
                    inflation_expectations_mich=round(float(row["inflation_expectations_mich"]), 2) if pd.notna(row.get("inflation_expectations_mich")) else None,
                    inflation_expectations_5y=round(float(row["inflation_expectations_5y"]), 2) if pd.notna(row.get("inflation_expectations_5y")) else None,
                )
                history.append(point)
            except Exception as e:
                logger.debug(f"Skipping inflation row: {e}")
                continue

        return current, history

    def _analyze_labor_tightness(self) -> Tuple[Optional[LaborTightnessMetrics], List[LaborTightnessChartPoint]]:
        """Analyze labor market tightness (V/U ratio)."""
        df = self.data_provider.get_labor_tightness_data()
        if df.empty:
            return None, []

        now = datetime.now(timezone.utc)
        latest = df.iloc[-1]

        current = LaborTightnessMetrics(
            timestamp=now,
            job_openings=float(latest["job_openings"]),
            unemployed=float(latest["unemployed"]),
            vacancy_unemployment_ratio=float(latest["vacancy_unemployment_ratio"]),
            unemployment_rate=float(latest["unemployment_rate"]) if pd.notna(latest.get("unemployment_rate")) else None,
            prime_age_lfpr=float(latest["prime_age_lfpr"]) if pd.notna(latest.get("prime_age_lfpr")) else None,
        )

        history = []
        for _, row in df.iterrows():
            try:
                point = LaborTightnessChartPoint(
                    date=row["timestamp"].strftime("%Y-%m-%d"),
                    job_openings=float(row["job_openings"]),
                    unemployed=float(row["unemployed"]),
                    vacancy_unemployment_ratio=round(float(row["vacancy_unemployment_ratio"]), 2),
                    unemployment_rate=round(float(row["unemployment_rate"]), 1) if pd.notna(row.get("unemployment_rate")) else None,
                    prime_age_lfpr=round(float(row["prime_age_lfpr"]), 1) if pd.notna(row.get("prime_age_lfpr")) else None,
                )
                history.append(point)
            except Exception as e:
                logger.debug(f"Skipping labor tightness row: {e}")
                continue

        return current, history

    def _calculate_shock_resistance(
        self,
        solvency: Optional[SolvencyMetrics],
        solvency_history: List[SolvencyMetrics],
    ) -> Optional[ShockResistanceScore]:
        """
        Calculate the composite Shock Resistance Score.
        
        Combines:
        - Household Equity Ratio (weight: 60%)
        - Corporate Cash Reserves (weight: 40%)
        
        Score is on a 0-10 scale.
        """
        if not solvency:
            return None

        now = datetime.now(timezone.utc)

        # Score household equity ratio (0-10)
        # 9x+ = 10, 5x = 5, below 5x = 0
        equity_ratio = solvency.household_equity_ratio
        if equity_ratio >= 10.0:
            household_score = 10.0
        elif equity_ratio >= 5.0:
            # Linear interpolation from 5 (score=5) to 10 (score=10)
            household_score = 5.0 + (equity_ratio - 5.0)
        else:
            # Linear interpolation from 0 (score=0) to 5 (score=5)
            household_score = equity_ratio

        # Score corporate cash (0-10)
        # This is harder without good data - use placeholder
        # Assume $4T+ is max score, $1T is baseline
        corporate_cash = solvency.corporate_cash or 0.0
        if corporate_cash >= 4.0:  # $4 trillion
            corporate_score = 10.0
        elif corporate_cash >= 1.0:
            corporate_score = 4.0 + (corporate_cash - 1.0) * 2  # Scale up to 10
        else:
            corporate_score = corporate_cash * 4.0  # Scale up to 4

        # If no corporate data, weight household more
        if solvency.corporate_cash is None:
            overall_score = household_score
            corporate_score = 0.0
        else:
            # Weighted average: 60% household, 40% corporate
            overall_score = (household_score * 0.6) + (corporate_score * 0.4)

        # Calculate percentile vs history
        percentile = 50.0
        if solvency_history:
            historical_ratios = [s.household_equity_ratio for s in solvency_history]
            below_count = sum(1 for r in historical_ratios if r < equity_ratio)
            percentile = (below_count / len(historical_ratios)) * 100

        return ShockResistanceScore(
            timestamp=now,
            household_score=round(household_score, 1),
            corporate_score=round(corporate_score, 1),
            overall_score=round(overall_score, 1),
            percentile_vs_history=round(percentile, 1),
        )

    # =========================================================================
    # CHART DATA GENERATION
    # =========================================================================

    def get_solvency_chart_data(
        self, history: List[SolvencyMetrics]
    ) -> List[SolvencyChartPoint]:
        """Generate chart data for solvency visualization."""
        return [
            SolvencyChartPoint(
                date=m.timestamp.strftime("%Y-%m-%d"),
                household_equity_ratio=round(m.household_equity_ratio, 2),
                household_net_worth=round(m.household_net_worth, 2),
                household_debt=round(m.household_debt, 2),
                corporate_cash=round(m.corporate_cash, 2) if m.corporate_cash else None,
                solvency_status=m.solvency_status,
            )
            for m in history
        ]

    def get_productivity_chart_data(
        self, history: List[ProductivityMetrics]
    ) -> List[ProductivityChartPoint]:
        """Generate chart data for productivity visualization."""
        return [
            ProductivityChartPoint(
                date=m.timestamp.strftime("%Y-%m-%d"),
                prime_age_participation=round(m.prime_age_participation, 1),
                output_gap_pct=round(m.output_gap_pct, 2),
                real_gdp=round(m.real_gdp, 2),
                potential_gdp=round(m.potential_gdp, 2),
                engine_status=m.engine_status,
            )
            for m in history
        ]

    def get_asset_integrity_chart_data(
        self, history: List[AssetIntegrityMetrics]
    ) -> List[AssetIntegrityChartPoint]:
        """Generate chart data for Tobin's Q visualization."""
        return [
            AssetIntegrityChartPoint(
                date=m.timestamp.strftime("%Y-%m-%d"),
                tobins_q=round(m.tobins_q, 2),
                market_value=round(m.market_value_equities, 2),
                replacement_cost=round(m.replacement_cost, 2),
                bubble_status=m.bubble_status,
            )
            for m in history
        ]


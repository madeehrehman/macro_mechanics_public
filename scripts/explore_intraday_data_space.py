"""
Explore Intraday Data Space

Investigates 1-minute EODHD data to understand:
1. What patterns exist at 1-minute scale?
2. How do patterns evolve over 30 minutes?
3. What features would be meaningful for regime detection?
4. How does macro context (Fed, yields, CPI) interact with intraday patterns?
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / 'src'))

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional
from loguru import logger

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import EODHDPriceData, MARKETDATA_SCHEMA
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from macro_mechanics.money_supply.data_provider import MoneySupplyDataProvider

# Set style
plt.style.use('seaborn-v0_8-darkgrid')
sns.set_palette("husl")


class IntradayDataExplorer:
    """Explore intraday data patterns for feature engineering."""
    
    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        self.db_settings = self.config.database
        
    def load_intraday_data(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
        bar_size: str = '1 min'
    ) -> pd.DataFrame:
        """Load 1-minute intraday data from EODHD."""
        logger.info(f"Loading {symbol} intraday data: {start_date} to {end_date}")
        
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())
        
        with marketdata_session_scope(self.db_settings) as session:
            bars = session.query(EODHDPriceData).filter(
                EODHDPriceData.symbol == symbol,
                EODHDPriceData.bar_size == bar_size,
                EODHDPriceData.date >= start_dt,
                EODHDPriceData.date <= end_dt,
            ).order_by(EODHDPriceData.date).all()
            
            if not bars:
                logger.warning(f"No data found for {symbol}")
                return pd.DataFrame()
            
            data = [{
                'timestamp': b.date,
                'open': b.open,
                'high': b.high,
                'low': b.low,
                'close': b.close,
                'volume': b.volume,
            } for b in bars]
            
            df = pd.DataFrame(data)
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df = df.set_index('timestamp')
            
            # Calculate returns
            df['return'] = df['close'].pct_change()
            df['log_return'] = np.log(df['close'] / df['close'].shift(1))
            
            # Filter to market hours (9:30 AM - 4:00 PM ET)
            df = df.between_time('09:30', '16:00')
            
            logger.info(f"Loaded {len(df)} bars for {symbol}")
            return df
    
    def load_macro_data(
        self,
        start_date: date,
        end_date: date
    ) -> pd.DataFrame:
        """Load daily macro data (Fed, yields, CPI)."""
        logger.info(f"Loading macro data: {start_date} to {end_date}")
        
        # Use WealthEffectDataProvider for yields (it has the right methods)
        wealth_provider = WealthEffectDataProvider(self.db_settings)
        
        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.max.time())
        
        # Fed data - use DFF (daily) instead of FEDFUNDS (monthly) for better coverage
        fed_provider = MoneySupplyDataProvider(self.db_settings)
        # Query DFF directly for daily data
        fed_funds = wealth_provider.get_fred_series("DFF", start_dt, end_dt)
        
        # Yields - use daily series (DGS10, DGS2) instead of monthly (GS10) for better coverage
        yield_10y = wealth_provider.get_fred_series("DGS10", start_dt, end_dt)
        yield_2y = wealth_provider.get_two_year_yield_history(
            start_date=start_dt,
            end_date=end_dt
        )  # This already uses DGS2 (daily)
        
        # CPI - monthly data, query with wider range to get most recent value
        # CPI is released monthly, so we need to go back further to capture the latest release
        cpi_start_dt = start_dt - timedelta(days=90)  # Go back 3 months to ensure we get latest CPI
        cpi = fed_provider.get_cpi_data(
            start_date=cpi_start_dt,
            end_date=end_dt
        )
        
        # Combine - create empty DataFrame with date index
        macro_df = pd.DataFrame(index=pd.date_range(start_date, end_date, freq='D'))
        
        # Add Fed Funds if available (DFF - daily series)
        if not fed_funds.empty and 'value' in fed_funds.columns:
            fed_funds['date'] = pd.to_datetime(fed_funds['timestamp']).dt.date
            # Handle duplicate dates by taking the last value per day
            fed_funds = fed_funds.drop_duplicates(subset='date', keep='last')
            fed_funds = fed_funds.set_index('date')
            macro_df['fed_funds'] = fed_funds['value']
        else:
            logger.warning("Fed Funds data (DFF) not available")
        
        # Add 10Y yield if available (DGS10 - daily series)
        if not yield_10y.empty and 'value' in yield_10y.columns:
            yield_10y['date'] = pd.to_datetime(yield_10y['timestamp']).dt.date
            # Handle duplicate dates by taking the last value per day
            yield_10y = yield_10y.drop_duplicates(subset='date', keep='last')
            yield_10y = yield_10y.set_index('date')
            macro_df['yield_10y'] = yield_10y['value']
        elif not yield_10y.empty:
            # Fallback: check if renamed column exists
            yield_10y['date'] = pd.to_datetime(yield_10y['timestamp']).dt.date
            yield_10y = yield_10y.drop_duplicates(subset='date', keep='last')
            yield_10y = yield_10y.set_index('date')
            if 'ten_year_yield' in yield_10y.columns:
                macro_df['yield_10y'] = yield_10y['ten_year_yield']
            elif 'value' in yield_10y.columns:
                macro_df['yield_10y'] = yield_10y['value']
        else:
            logger.warning("10Y yield data not available")
        
        # Add 2Y yield if available
        if not yield_2y.empty:
            yield_2y['date'] = pd.to_datetime(yield_2y['timestamp']).dt.date
            # Handle duplicate dates by taking the last value per day
            yield_2y = yield_2y.drop_duplicates(subset='date', keep='last')
            yield_2y = yield_2y.set_index('date')
            # Column is renamed to 'two_year_yield' by the method
            if 'two_year_yield' in yield_2y.columns:
                macro_df['yield_2y'] = yield_2y['two_year_yield']
            elif 'value' in yield_2y.columns:
                macro_df['yield_2y'] = yield_2y['value']
        else:
            logger.warning("2Y yield data not available")
        
        # Add CPI if available (monthly data, will be forward-filled)
        if not cpi.empty and 'value' in cpi.columns:
            cpi['date'] = pd.to_datetime(cpi['timestamp']).dt.date
            # Handle duplicate dates by taking the last value per day
            cpi = cpi.drop_duplicates(subset='date', keep='last')
            cpi = cpi.set_index('date')
            # Get the most recent CPI value (even if it's before start_date)
            most_recent_cpi = cpi['value'].iloc[-1] if len(cpi) > 0 else None
            most_recent_cpi_date = cpi.index[-1] if len(cpi) > 0 else None
            if most_recent_cpi is not None and most_recent_cpi_date is not None:
                # Align CPI to our date range
                # First, reindex to daily frequency and forward-fill
                date_range = pd.date_range(start_date, end_date, freq='D')
                cpi_daily = cpi.reindex(date_range)
                # Forward fill using ffill()
                cpi_daily = cpi_daily.ffill()
                # Format date for logging (handle both date and datetime objects)
                if hasattr(most_recent_cpi_date, 'date'):
                    date_str = most_recent_cpi_date.date()
                else:
                    date_str = most_recent_cpi_date
                # If still no values in range (CPI is older than start_date), fill with most recent
                if cpi_daily['value'].isna().all():
                    macro_df['cpi'] = most_recent_cpi
                    logger.info(f"CPI data: using most recent value {most_recent_cpi:.2f} from {date_str} (forward-filled)")
                else:
                    macro_df['cpi'] = cpi_daily['value']
                    logger.info(f"CPI data loaded: {cpi_daily['value'].notna().sum()} days with data, most recent {most_recent_cpi:.2f} from {date_str}")
            else:
                logger.warning("CPI data empty after processing")
        else:
            logger.warning("CPI data not available")
        
        # Calculate spreads if both yields available
        if 'yield_10y' in macro_df.columns and 'yield_2y' in macro_df.columns:
            macro_df['curve_10y2y'] = macro_df['yield_10y'] - macro_df['yield_2y']
        
        # Forward fill (macro data is daily/weekly/monthly)
        # Use ffill() instead of fillna(method='ffill') for newer pandas
        try:
            macro_df = macro_df.ffill()
        except AttributeError:
            # Fallback for older pandas
            macro_df = macro_df.fillna(method='ffill')
        
        logger.info(f"Loaded macro data: {len(macro_df)} days, columns: {list(macro_df.columns)}")
        return macro_df
    
    def compute_temporal_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute multi-scale temporal features."""
        logger.info("Computing temporal features...")
        
        # Multi-scale returns
        df['return_1m'] = df['return']
        df['return_5m'] = df['close'].pct_change(5)
        df['return_15m'] = df['close'].pct_change(15)
        df['return_30m'] = df['close'].pct_change(30)
        
        # Multi-scale momentum
        df['momentum_1m'] = df['return_1m']
        df['momentum_5m'] = df['return_5m']
        df['momentum_15m'] = df['return_15m']
        df['momentum_30m'] = df['return_30m']
        
        # Momentum acceleration (2nd derivative)
        df['momentum_accel_5m'] = df['momentum_5m'].diff()
        df['momentum_accel_15m'] = df['momentum_15m'].diff()
        df['momentum_accel_30m'] = df['momentum_30m'].diff()
        
        # Momentum consistency (std across windows)
        df['momentum_consistency'] = df[['momentum_1m', 'momentum_5m', 'momentum_15m', 'momentum_30m']].std(axis=1)
        
        # Realized volatility (multi-scale)
        df['rv_1m'] = df['return'].abs()
        df['rv_5m'] = df['return'].rolling(5).std()
        df['rv_15m'] = df['return'].rolling(15).std()
        df['rv_30m'] = df['return'].rolling(30).std()
        
        # Volume evolution
        df['volume_1m'] = df['volume']
        df['volume_5m'] = df['volume'].rolling(5).mean()
        df['volume_15m'] = df['volume'].rolling(15).mean()
        df['volume_30m'] = df['volume'].rolling(30).mean()
        df['volume_accel'] = df['volume_30m'].diff()
        
        # Regime establishment score (30-minute consistency)
        # Count how many 1-minute bars align with 30-minute trend
        df['trend_30m_sign'] = np.sign(df['momentum_30m'])
        df['trend_1m_sign'] = np.sign(df['momentum_1m'])
        df['trend_alignment'] = (df['trend_1m_sign'] == df['trend_30m_sign']).astype(int)
        df['regime_establishment_30m'] = df['trend_alignment'].rolling(30, min_periods=15).mean()
        
        return df
    
    def analyze_regime_patterns(
        self,
        spy_df: pd.DataFrame,
        tlt_df: pd.DataFrame,
        macro_df: pd.DataFrame
    ) -> Dict:
        """Analyze regime patterns in intraday data."""
        logger.info("Analyzing regime patterns...")
        
        # Merge SPY and TLT
        merged = pd.merge(
            spy_df[['close', 'return', 'volume', 'momentum_30m', 'regime_establishment_30m']],
            tlt_df[['close', 'return', 'volume', 'momentum_30m']],
            left_index=True,
            right_index=True,
            suffixes=('_spy', '_tlt')
        )
        
        # SPY-TLT correlation (30-minute rolling)
        merged['spy_tlt_corr_30m'] = merged['return_spy'].rolling(30).corr(merged['return_tlt'])
        
        # SPY-TLT divergence
        merged['spy_tlt_divergence'] = merged['momentum_30m_spy'] - merged['momentum_30m_tlt']
        
        # Add date for macro merge
        merged['date'] = merged.index.date
        
        # Merge with macro (forward fill intraday)
        if not macro_df.empty:
            # Convert index to date for merging
            macro_df_for_merge = macro_df.reset_index()
            # The index column is now 'index' (DatetimeIndex), convert to date
            macro_df_for_merge['date'] = pd.to_datetime(macro_df_for_merge['index']).dt.date
            macro_df_for_merge = macro_df_for_merge.drop(columns=['index'])
            
            # Only merge columns that actually exist
            available_macro_cols = [col for col in ['fed_funds', 'curve_10y2y', 'cpi', 'yield_10y', 'yield_2y'] 
                                   if col in macro_df_for_merge.columns]
            if available_macro_cols:
                merged = merged.merge(
                    macro_df_for_merge[['date'] + available_macro_cols],
                    on='date',
                    how='left'
                )
                # Forward fill macro data (daily/weekly/monthly) across intraday bars
                try:
                    merged = merged.ffill()
                except AttributeError:
                    merged = merged.fillna(method='ffill')
            else:
                logger.warning("No macro data columns available for merge")
        
        # Identify regime periods
        # Risk-on: SPY momentum > 0, TLT momentum < 0, correlation < 0
        merged['risk_on_signal'] = (
            (merged['momentum_30m_spy'] > 0.001) & 
            (merged['momentum_30m_tlt'] < -0.0005) &
            (merged['spy_tlt_corr_30m'] < 0)
        ).astype(int)
        
        # Risk-off: SPY momentum < 0, TLT momentum > 0, correlation > 0
        merged['risk_off_signal'] = (
            (merged['momentum_30m_spy'] < -0.001) & 
            (merged['momentum_30m_tlt'] > 0.0005) &
            (merged['spy_tlt_corr_30m'] > 0)
        ).astype(int)
        
        return {
            'data': merged,
            'risk_on_periods': merged[merged['risk_on_signal'] == 1],
            'risk_off_periods': merged[merged['risk_off_signal'] == 1],
        }
    
    def visualize_patterns(self, analysis: Dict, output_dir: Path = Path('data/exploration')):
        """Visualize intraday patterns."""
        output_dir.mkdir(parents=True, exist_ok=True)
        
        df = analysis['data']
        
        # 1. Multi-scale momentum
        fig, axes = plt.subplots(2, 2, figsize=(16, 10))
        
        # Plot 1: Momentum evolution (use SPY data)
        ax = axes[0, 0]
        sample = df.iloc[1000:1300]  # Sample 5 hours
        # Check which columns exist (after merge, they have _spy suffix)
        momentum_1m_col = 'momentum_1m_spy' if 'momentum_1m_spy' in sample.columns else 'momentum_1m'
        momentum_5m_col = 'momentum_5m_spy' if 'momentum_5m_spy' in sample.columns else 'momentum_5m'
        momentum_15m_col = 'momentum_15m_spy' if 'momentum_15m_spy' in sample.columns else 'momentum_15m'
        momentum_30m_col = 'momentum_30m_spy' if 'momentum_30m_spy' in sample.columns else 'momentum_30m'
        
        if momentum_1m_col in sample.columns:
            ax.plot(sample.index, sample[momentum_1m_col], label='1m', alpha=0.5)
        if momentum_5m_col in sample.columns:
            ax.plot(sample.index, sample[momentum_5m_col], label='5m', alpha=0.7)
        if momentum_15m_col in sample.columns:
            ax.plot(sample.index, sample[momentum_15m_col], label='15m', alpha=0.8)
        if momentum_30m_col in sample.columns:
            ax.plot(sample.index, sample[momentum_30m_col], label='30m', linewidth=2)
        ax.set_title('Multi-Scale Momentum Evolution (SPY)')
        ax.set_ylabel('Return')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # Plot 2: Regime establishment (use SPY data)
        ax = axes[0, 1]
        regime_col = 'regime_establishment_30m_spy' if 'regime_establishment_30m_spy' in sample.columns else 'regime_establishment_30m'
        if regime_col in sample.columns:
            ax.plot(sample.index, sample[regime_col], label='Establishment Score', color='purple')
        ax.axhline(y=0.7, color='r', linestyle='--', label='Strong Threshold')
        ax.set_title('Regime Establishment Score (30-min, SPY)')
        ax.set_ylabel('Score (0-1)')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # Plot 3: SPY-TLT correlation
        ax = axes[1, 0]
        if 'spy_tlt_corr_30m' in sample.columns:
            ax.plot(sample.index, sample['spy_tlt_corr_30m'], label='30m Correlation', color='green')
        ax.axhline(y=0, color='k', linestyle='-', alpha=0.3)
        ax.set_title('SPY-TLT Correlation (30-min)')
        ax.set_ylabel('Correlation')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # Plot 4: Volume evolution
        ax = axes[1, 1]
        if 'volume_30m_spy' in sample.columns:
            ax.plot(sample.index, sample['volume_30m_spy'], label='SPY Volume', alpha=0.7)
        if 'volume_30m_tlt' in sample.columns:
            ax.plot(sample.index, sample['volume_30m_tlt'], label='TLT Volume', alpha=0.7)
        ax.set_title('Volume Evolution (30-min)')
        ax.set_ylabel('Volume')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(output_dir / 'temporal_patterns.png', dpi=150, bbox_inches='tight')
        logger.info(f"Saved temporal patterns to {output_dir / 'temporal_patterns.png'}")
        
        # 2. Regime periods
        fig, axes = plt.subplots(3, 1, figsize=(16, 12))
        
        sample = df.iloc[1000:2000]  # Longer sample
        
        # Plot 1: Prices with regime signals
        ax = axes[0]
        ax.plot(sample.index, sample['close_spy'], label='SPY', alpha=0.7)
        ax.plot(sample.index, sample['close_tlt'], label='TLT', alpha=0.7)
        risk_on = sample[sample['risk_on_signal'] == 1]
        risk_off = sample[sample['risk_off_signal'] == 1]
        ax.scatter(risk_on.index, risk_on['close_spy'], color='green', marker='^', s=50, label='Risk-On', alpha=0.5)
        ax.scatter(risk_off.index, risk_off['close_spy'], color='red', marker='v', s=50, label='Risk-Off', alpha=0.5)
        ax.set_title('Prices with Regime Signals')
        ax.set_ylabel('Price')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # Plot 2: Momentum with regime
        ax = axes[1]
        if 'momentum_30m_spy' in sample.columns:
            ax.plot(sample.index, sample['momentum_30m_spy'], label='SPY 30m', alpha=0.7)
        if 'momentum_30m_tlt' in sample.columns:
            ax.plot(sample.index, sample['momentum_30m_tlt'], label='TLT 30m', alpha=0.7)
        ax.axhline(y=0, color='k', linestyle='-', alpha=0.3)
        ax.set_title('30-Minute Momentum')
        ax.set_ylabel('Return')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        # Plot 3: Correlation with regime
        ax = axes[2]
        ax.plot(sample.index, sample['spy_tlt_corr_30m'], label='SPY-TLT Corr', color='purple')
        ax.axhline(y=0, color='k', linestyle='-', alpha=0.3)
        ax.set_title('SPY-TLT Correlation (30-min)')
        ax.set_ylabel('Correlation')
        ax.set_xlabel('Time')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(output_dir / 'regime_patterns.png', dpi=150, bbox_inches='tight')
        logger.info(f"Saved regime patterns to {output_dir / 'regime_patterns.png'}")
        
        plt.close('all')
    
    def generate_summary_stats(self, analysis: Dict) -> pd.DataFrame:
        """Generate summary statistics."""
        df = analysis['data']
        
        stats = {
            'Feature': [],
            'Mean': [],
            'Std': [],
            'Min': [],
            'Max': [],
            'Skew': [],
            'Kurtosis': [],
        }
        
        # Use column names that exist after merge (with _spy/_tlt suffixes)
        features = [
            'momentum_1m_spy', 'momentum_5m_spy', 'momentum_15m_spy', 'momentum_30m_spy',
            'regime_establishment_30m_spy',
            'spy_tlt_corr_30m',
            'volume_30m_spy', 'volume_30m_tlt',
            'rv_30m_spy',
        ]
        
        # Filter to only features that actually exist
        features = [f for f in features if f in df.columns]
        
        for feat in features:
            if feat in df.columns:
                stats['Feature'].append(feat)
                stats['Mean'].append(df[feat].mean())
                stats['Std'].append(df[feat].std())
                stats['Min'].append(df[feat].min())
                stats['Max'].append(df[feat].max())
                stats['Skew'].append(df[feat].skew())
                stats['Kurtosis'].append(df[feat].kurtosis())
        
        return pd.DataFrame(stats)


def main():
    """Main exploration function."""
    logger.info("Starting intraday data exploration...")
    
    explorer = IntradayDataExplorer()
    
    # Load recent data (last 30 days)
    end_date = date.today()
    start_date = end_date - timedelta(days=30)
    
    # Load intraday data
    spy_df = explorer.load_intraday_data('SPY', start_date, end_date)
    tlt_df = explorer.load_intraday_data('TLT', start_date, end_date)
    
    if spy_df.empty or tlt_df.empty:
        logger.error("No intraday data available. Check EODHD data ingestion.")
        return
    
    # Compute temporal features
    spy_df = explorer.compute_temporal_features(spy_df)
    tlt_df = explorer.compute_temporal_features(tlt_df)
    
    # Load macro data
    macro_df = explorer.load_macro_data(start_date, end_date)
    
    # Analyze patterns
    analysis = explorer.analyze_regime_patterns(spy_df, tlt_df, macro_df)
    
    # Generate summary
    stats = explorer.generate_summary_stats(analysis)
    print("\n" + "="*70)
    print("SUMMARY STATISTICS")
    print("="*70)
    print(stats.to_string(index=False))
    
    # Visualize
    explorer.visualize_patterns(analysis)
    
    logger.info("Exploration complete! Check data/exploration/ for visualizations.")


if __name__ == '__main__':
    main()


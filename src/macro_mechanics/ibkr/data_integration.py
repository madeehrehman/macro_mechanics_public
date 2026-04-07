"""
IBKR Data Integration for RL Training

Loads harvested IBKR data and integrates it with the regime feature pipeline.
Provides a unified data source combining:
- IBKR price data (ETFs, commodities, VIX)
- FRED macro data (yields, Fed balance sheet, etc.)
- Fed sentiment data

USAGE:
    from macro_mechanics.ibkr.data_integration import load_expanded_training_data
    
    df = load_expanded_training_data(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 31),
        use_ibkr=True,  # Use IBKR data if available
    )
"""

import pandas as pd
import numpy as np
from datetime import date
from pathlib import Path
from typing import Optional, Dict


IBKR_DATA_DIR = Path("data/ibkr")


def load_ibkr_prices(
    symbols: Optional[list] = None,
    bar_size: str = "1day",
) -> Optional[pd.DataFrame]:
    """
    Load IBKR price data from harvested CSV files.
    
    Returns:
        DataFrame with columns: date, symbol, open, high, low, close, volume
        Pivoted to have {symbol}_CLOSE, {symbol}_VOLUME columns
    """
    combined_file = IBKR_DATA_DIR / f"all_instruments_{bar_size}.csv"
    
    if not combined_file.exists():
        print(f"IBKR data not found at {combined_file}")
        print("Run: python -m macro_mechanics.ibkr.data_harvester --port 7496 --years 10")
        return None
    
    df = pd.read_csv(combined_file)
    df['date'] = pd.to_datetime(df['date'])
    
    if symbols:
        df = df[df['symbol'].isin(symbols)]
    
    # Pivot to wide format
    price_df = df.pivot(index='date', columns='symbol', values='close')
    price_df.columns = [f"{col}_CLOSE" for col in price_df.columns]
    
    volume_df = df.pivot(index='date', columns='symbol', values='volume')
    volume_df.columns = [f"{col}_VOLUME" for col in volume_df.columns]
    
    result = price_df.join(volume_df)
    result = result.reset_index()
    
    return result


def map_ibkr_to_yfinance_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Map IBKR column names to match existing yfinance column naming.
    
    IBKR uses: SPY_CLOSE
    yfinance uses: SPY_CLOSE (same!) or sometimes symbol-specific formats
    
    This ensures compatibility with the regime features pipeline.
    """
    # Mapping for any column name differences
    column_mapping = {
        # Commodities (IBKR ETFs → yfinance futures)
        "GLD_CLOSE": "GC=F_CLOSE",  # Gold ETF → Gold futures
        "USO_CLOSE": "CL=F_CLOSE",  # Oil ETF → Crude futures
        "CPER_CLOSE": "HG=F_CLOSE", # Copper ETF → Copper futures
        
        # Keep VIX as is (same name)
        # "VIX_CLOSE": "^VIX_CLOSE",  # Uncomment if needed
    }
    
    # Only rename if the source column exists and target doesn't
    for old_name, new_name in column_mapping.items():
        if old_name in df.columns and new_name not in df.columns:
            df = df.rename(columns={old_name: new_name})
    
    return df


def load_expanded_training_data(
    start_date: date = date(2016, 1, 1),
    end_date: date = date(2024, 12, 31),
    use_ibkr: bool = True,
) -> pd.DataFrame:
    """
    Load expanded training data combining IBKR prices with FRED macro data.
    
    This is the main entry point for loading training data.
    Falls back to yfinance if IBKR data is not available.
    
    Args:
        start_date: Start date for data
        end_date: End date for data
        use_ibkr: Whether to use IBKR data (if available)
    
    Returns:
        DataFrame ready for the Money Rotation environment
    """
    from macro_mechanics.config import Config
    from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
    from macro_mechanics.wealth_effect.money_rotation_environment import compute_rotation_signals
    
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    
    # Build base feature matrix (uses existing sources)
    print(f"Building feature matrix from {start_date} to {end_date}...")
    df = pipeline.build_feature_matrix(
        start_date=start_date,
        end_date=end_date,
        include_labels=False,
    )
    
    # Try to enhance with IBKR data if available and requested
    if use_ibkr:
        ibkr_df = load_ibkr_prices()
        
        if ibkr_df is not None:
            print(f"Enhancing with IBKR data: {len(ibkr_df)} rows")
            
            # Map column names
            ibkr_df = map_ibkr_to_yfinance_columns(ibkr_df)
            
            # Filter to date range
            ibkr_df = ibkr_df[
                (ibkr_df['date'] >= pd.Timestamp(start_date)) &
                (ibkr_df['date'] <= pd.Timestamp(end_date))
            ]
            
            # Merge on date (IBKR data takes precedence for overlapping columns)
            df['date'] = pd.to_datetime(df['date'])
            
            # Find columns to update from IBKR
            ibkr_cols = [c for c in ibkr_df.columns if c != 'date' and c in df.columns]
            
            if ibkr_cols:
                print(f"Updating {len(ibkr_cols)} columns from IBKR data")
                
                # Merge and use IBKR values where available
                merged = df.merge(
                    ibkr_df[['date'] + ibkr_cols],
                    on='date',
                    how='left',
                    suffixes=('', '_ibkr')
                )
                
                # Replace with IBKR values where available
                for col in ibkr_cols:
                    ibkr_col = f"{col}_ibkr"
                    if ibkr_col in merged.columns:
                        merged[col] = merged[ibkr_col].fillna(merged[col])
                        merged = merged.drop(columns=[ibkr_col])
                
                df = merged
            
            # Add new columns from IBKR that don't exist
            new_cols = [c for c in ibkr_df.columns if c != 'date' and c not in df.columns]
            if new_cols:
                print(f"Adding {len(new_cols)} new columns from IBKR: {new_cols[:5]}...")
                df = df.merge(ibkr_df[['date'] + new_cols], on='date', how='left')
    
    # Compute rotation signals
    print("Computing rotation signals...")
    df = compute_rotation_signals(df)
    
    print(f"Final dataset: {len(df)} rows, {len(df.columns)} columns")
    print(f"Date range: {df['date'].min()} to {df['date'].max()}")
    
    return df


def get_data_summary() -> Dict:
    """Get summary of available data sources."""
    summary = {
        'ibkr_available': False,
        'ibkr_instruments': 0,
        'ibkr_date_range': None,
        'ibkr_rows': 0,
    }
    
    combined_file = IBKR_DATA_DIR / "all_instruments_1day.csv"
    if combined_file.exists():
        df = pd.read_csv(combined_file)
        summary['ibkr_available'] = True
        summary['ibkr_instruments'] = df['symbol'].nunique()
        summary['ibkr_date_range'] = (df['date'].min(), df['date'].max())
        summary['ibkr_rows'] = len(df)
    
    return summary


if __name__ == "__main__":
    # Test the integration
    summary = get_data_summary()
    print("Data Summary:")
    print(f"  IBKR Available: {summary['ibkr_available']}")
    if summary['ibkr_available']:
        print(f"  IBKR Instruments: {summary['ibkr_instruments']}")
        print(f"  IBKR Date Range: {summary['ibkr_date_range']}")
        print(f"  IBKR Rows: {summary['ibkr_rows']:,}")


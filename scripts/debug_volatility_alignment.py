"""
Debug Volatility Data Alignment

Check if VIX3M and Skew data are properly aligned with the feature matrix dates.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from datetime import date, datetime, timezone

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import MacroSeriesValue
from sqlalchemy import and_


def debug_volatility_alignment():
    """Debug VIX3M and Skew date alignment."""
    print("=" * 70)
    print("DEBUGGING VOLATILITY DATA ALIGNMENT")
    print("=" * 70)
    
    config = Config()
    
    # Get sample feature matrix dates
    print("\n1. Getting sample feature matrix dates...")
    from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
    pipeline = RegimeFeaturePipeline(config.database, include_strategic_features=True)
    df_features = pipeline.build_feature_matrix(
        start_date=date(2022, 11, 1),  # When CBOE data starts
        end_date=date(2022, 12, 31),
        include_labels=False,
    )
    
    if df_features.empty:
        print("ERROR: No feature data")
        return
    
    print(f"   Feature matrix: {len(df_features)} rows")
    print(f"   Date range: {df_features['date'].min()} to {df_features['date'].max()}")
    print(f"   Sample dates: {df_features['date'].head(5).tolist()}")
    
    # Check date types
    print(f"\n   Date column type: {df_features['date'].dtype}")
    print(f"   Sample date values: {df_features['date'].head(3).values}")
    
    # Get CBOE data directly
    print("\n2. Fetching CBOE data directly from database...")
    start_dt = datetime(2022, 11, 1, tzinfo=timezone.utc)
    end_dt = datetime(2022, 12, 31, tzinfo=timezone.utc)
    
    with marketdata_session_scope(config.database) as session:
        # VIX3M
        vix3m_data = session.query(
            MacroSeriesValue.timestamp,
            MacroSeriesValue.value
        ).filter(
            and_(
                MacroSeriesValue.series_id == 'VIX3M_INDEX',
                MacroSeriesValue.source == 'cboe',
                MacroSeriesValue.timestamp >= start_dt,
                MacroSeriesValue.timestamp <= end_dt
            )
        ).order_by(MacroSeriesValue.timestamp).limit(10).all()
        
        print(f"\n   VIX3M data (first 10):")
        for row in vix3m_data:
            print(f"     {row.timestamp} (type: {type(row.timestamp)}) = {row.value}")
        
        # Skew
        skew_data = session.query(
            MacroSeriesValue.timestamp,
            MacroSeriesValue.value
        ).filter(
            and_(
                MacroSeriesValue.series_id == 'SKU_INDEX',
                MacroSeriesValue.source == 'cboe',
                MacroSeriesValue.timestamp >= start_dt,
                MacroSeriesValue.timestamp <= end_dt
            )
        ).order_by(MacroSeriesValue.timestamp).limit(10).all()
        
        print(f"\n   Skew data (first 10):")
        for row in skew_data:
            print(f"     {row.timestamp} (type: {type(row.timestamp)}) = {row.value}")
    
    # Test merge manually
    print("\n3. Testing manual merge...")
    
    # Convert feature dates to datetime
    df_features['date_dt'] = pd.to_datetime(df_features['date'])
    print(f"   Feature date_dt type: {df_features['date_dt'].dtype}")
    print(f"   Sample date_dt: {df_features['date_dt'].head(3).values}")
    
    # Create VIX3M DataFrame
    if vix3m_data:
        vix3m_df = pd.DataFrame([
            {'date_dt': pd.to_datetime(row.timestamp), 'vix3m': row.value}
            for row in vix3m_data
        ])
        print(f"\n   VIX3M DataFrame:")
        print(f"     Shape: {vix3m_df.shape}")
        print(f"     date_dt type: {vix3m_df['date_dt'].dtype}")
        print(f"     Sample dates: {vix3m_df['date_dt'].head(3).values}")
        
        # Check timezone
        if pd.api.types.is_datetime64tz_dtype(vix3m_df['date_dt']):
            print(f"     HAS TIMEZONE: {vix3m_df['date_dt'].dt.tz}")
            vix3m_df['date_dt'] = vix3m_df['date_dt'].dt.tz_localize(None)
            print(f"     After tz removal: {vix3m_df['date_dt'].dtype}")
        
        # Try merge
        merged = pd.merge(
            df_features[['date_dt', 'date', 'vix']].head(20),
            vix3m_df,
            on='date_dt',
            how='left',
        )
        
        print(f"\n   Merge result:")
        print(f"     Merged shape: {merged.shape}")
        print(f"     VIX3M non-null: {merged['vix3m'].notna().sum()}")
        if merged['vix3m'].notna().any():
            print(f"     Sample merged values:")
            print(merged[merged['vix3m'].notna()][['date', 'vix', 'vix3m']].head())
        else:
            print(f"     ⚠️ NO MATCHES - DATE ALIGNMENT ISSUE!")
            print(f"     Feature dates: {df_features['date_dt'].head(5).tolist()}")
            print(f"     VIX3M dates: {vix3m_df['date_dt'].head(5).tolist()}")
    
    print("\n" + "=" * 70)


if __name__ == "__main__":
    debug_volatility_alignment()


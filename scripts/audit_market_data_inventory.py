"""
Market Data Inventory & Completeness Audit

GOAL: Complete inventory of all market data features:
- All tickers/ETFs (stocks, sectors, bonds, commodities)
- All yield data (treasury yields, spreads)
- Intraday vs daily availability
- Data completeness by date range
- Missing data analysis

This is the foundation for fixing data quality issues.
"""

import sys
sys.path.insert(0, 'src')

import pandas as pd
import numpy as np
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from collections import defaultdict

from macro_mechanics.config import Config
from macro_mechanics.ibkr.market_data_provider import IBKRMarketDataProvider
from macro_mechanics.wealth_effect.data_provider import WealthEffectDataProvider
from sqlalchemy import create_engine, text


class MarketDataInventory:
    """Comprehensive inventory of all market data sources."""
    
    def __init__(self):
        self.config = Config()
        self.ibkr_provider = IBKRMarketDataProvider()
        self.wealth_provider = WealthEffectDataProvider(self.config.database)
        
        # Inventory storage
        self.inventory = {
            'equity_etfs': [],
            'sector_etfs': [],
            'bond_etfs': [],
            'commodity_etfs': [],
            'volatility': [],
            'yields': [],
            'spreads': [],
            'macro': [],
            'intraday_available': [],
        }
        
    def audit_ibkr_tickers(self) -> Dict[str, pd.DataFrame]:
        """Audit all IBKR tickers in database."""
        print("="*70)
        print("IBKR TICKER INVENTORY")
        print("="*70)
        
        try:
            from macro_mechanics.database.models import MARKETDATA_SCHEMA
            
            engine = create_engine(self.config.database.marketdata_url)
            
            # Get all symbols
            query = f"""
                SELECT 
                    symbol,
                    MIN(date) as first_date,
                    MAX(date) as last_date,
                    COUNT(*) as row_count,
                    COUNT(DISTINCT date) as unique_dates,
                    MIN(bar_size) as min_bar_size,
                    MAX(bar_size) as max_bar_size
                FROM {MARKETDATA_SCHEMA}.ibkr_price_data
                GROUP BY symbol
                ORDER BY symbol
            """
            
            df = pd.read_sql(text(query), engine)
            
            if len(df) == 0:
                print("⚠️  No IBKR data found in database")
                return {}
            
            print(f"\n✅ Found {len(df)} symbols in IBKR database")
            print(f"\nDate Range: {df['first_date'].min()} to {df['last_date'].max()}")
            
            # Categorize symbols
            categories = {
                'equity_etfs': ['SPY', 'QQQ', 'IWM', 'RSP'],
                'sector_etfs': ['XLK', 'XLY', 'XLP', 'XLU', 'XLI', 'XLF', 'XLE', 'XLV', 'XLB', 'XME'],
                'bond_etfs': ['TLT', 'IEF', 'SHY', 'LQD', 'HYG'],
                'commodity_etfs': ['GLD', 'USO', 'CPER', 'DBA'],
                'volatility': ['VIX', 'VIXY'],
            }
            
            results = {}
            for category, symbols in categories.items():
                cat_df = df[df['symbol'].isin(symbols)].copy()
                if len(cat_df) > 0:
                    results[category] = cat_df
                    print(f"\n{category.upper().replace('_', ' ')} ({len(cat_df)} symbols):")
                    for _, row in cat_df.iterrows():
                        completeness = (row['unique_dates'] / 
                                      ((row['last_date'] - row['first_date']).days + 1) * 100)
                        status = "✅" if completeness > 95 else "⚠️" if completeness > 80 else "❌"
                        print(f"  {status} {row['symbol']:6s} | "
                              f"{row['first_date']} to {row['last_date']} | "
                              f"{row['row_count']:6,} rows | "
                              f"{completeness:5.1f}% complete")
            
            # Check for intraday data
            intraday_query = f"""
                SELECT DISTINCT symbol, bar_size
                FROM {MARKETDATA_SCHEMA}.ibkr_price_data
                WHERE bar_size != '1 day'
                ORDER BY symbol, bar_size
            """
            intraday_df = pd.read_sql(text(intraday_query), engine)
            
            if len(intraday_df) > 0:
                print(f"\n📊 INTRADAY DATA AVAILABLE ({len(intraday_df)} symbol-bar_size combinations):")
                for _, row in intraday_df.iterrows():
                    print(f"  {row['symbol']:6s} | {row['bar_size']}")
                results['intraday'] = intraday_df
            else:
                print("\n⚠️  No intraday data found (only daily bars)")
            
            return results
            
        except Exception as e:
            print(f"❌ Error auditing IBKR data: {e}")
            return {}
    
    def audit_yield_data(self) -> Dict[str, pd.DataFrame]:
        """Audit all yield data from FRED."""
        print("\n" + "="*70)
        print("YIELD DATA INVENTORY (FRED)")
        print("="*70)
        
        try:
            # FRED series for yields
            yield_series = {
                'yield_3m': 'DGS3MO',  # 3-Month Treasury
                'yield_6m': 'DGS6MO',  # 6-Month Treasury
                'yield_1y': 'DGS1',    # 1-Year Treasury
                'yield_2y': 'DGS2',    # 2-Year Treasury
                'yield_5y': 'DGS5',    # 5-Year Treasury
                'yield_10y': 'DGS10',  # 10-Year Treasury
                'yield_30y': 'DGS30',  # 30-Year Treasury
                'fed_funds': 'DFF',     # Federal Funds Rate
            }
            
            results = {}
            all_yields = []
            
            for name, series_id in yield_series.items():
                try:
                    df = self.wealth_provider.get_fred_series(series_id)
                    if df is not None and len(df) > 0:
                        df = df.rename(columns={'value': name})
                        results[name] = df
                        
                        first_date = df['date'].min()
                        last_date = df['date'].max()
                        missing_pct = (df[name].isna().sum() / len(df) * 100)
                        
                        status = "✅" if missing_pct < 5 else "⚠️" if missing_pct < 20 else "❌"
                        print(f"  {status} {name:12s} ({series_id:8s}) | "
                              f"{first_date.date()} to {last_date.date()} | "
                              f"{missing_pct:5.1f}% missing")
                        
                        all_yields.append(df)
                except Exception as e:
                    print(f"  ❌ {name:12s} ({series_id:8s}) | ERROR: {e}")
            
            # Calculate spreads
            if len(all_yields) > 1:
                print(f"\n📊 YIELD SPREADS:")
                # Merge all yields
                merged = all_yields[0]
                for df in all_yields[1:]:
                    merged = merged.merge(df, on='date', how='outer')
                
                # Calculate key spreads
                if 'yield_10y' in merged.columns and 'yield_2y' in merged.columns:
                    merged['spread_10y2y'] = merged['yield_10y'] - merged['yield_2y']
                    missing = merged['spread_10y2y'].isna().sum() / len(merged) * 100
                    print(f"  ✅ spread_10y2y | {missing:5.1f}% missing")
                
                if 'yield_10y' in merged.columns and 'yield_3m' in merged.columns:
                    merged['spread_10y3m'] = merged['yield_10y'] - merged['yield_3m']
                    missing = merged['spread_10y3m'].isna().sum() / len(merged) * 100
                    print(f"  ✅ spread_10y3m | {missing:5.1f}% missing")
                
                results['spreads'] = merged
            
            return results
            
        except Exception as e:
            print(f"❌ Error auditing yield data: {e}")
            return {}
    
    def audit_macro_data(self) -> Dict[str, pd.DataFrame]:
        """Audit macro data (CPI, liquidity, etc.)."""
        print("\n" + "="*70)
        print("MACRO DATA INVENTORY (FRED)")
        print("="*70)
        
        try:
            results = {}
            
            # CPI
            try:
                cpi_df = self.wealth_provider.get_cpi_data()
                if cpi_df is not None and len(cpi_df) > 0:
                    missing = cpi_df['cpi_yoy'].isna().sum() / len(cpi_df) * 100
                    status = "✅" if missing < 5 else "⚠️" if missing < 20 else "❌"
                    print(f"  {status} CPI (YoY) | {cpi_df['date'].min().date()} to {cpi_df['date'].max().date()} | {missing:5.1f}% missing")
                    results['cpi'] = cpi_df
            except Exception as e:
                print(f"  ❌ CPI | ERROR: {e}")
            
            # Liquidity data
            try:
                liq_df = self.wealth_provider.get_net_liquidity_data()
                if liq_df is not None and len(liq_df) > 0:
                    missing = liq_df['net_liquidity'].isna().sum() / len(liq_df) * 100
                    status = "✅" if missing < 5 else "⚠️" if missing < 20 else "❌"
                    print(f"  {status} Net Liquidity | {liq_df['date'].min().date()} to {liq_df['date'].max().date()} | {missing:5.1f}% missing")
                    results['liquidity'] = liq_df
            except Exception as e:
                print(f"  ❌ Net Liquidity | ERROR: {e}")
            
            # HY Spread
            try:
                hy_df = self.wealth_provider.get_hy_spread_data()
                if hy_df is not None and len(hy_df) > 0:
                    missing = hy_df['hy_spread'].isna().sum() / len(hy_df) * 100
                    status = "✅" if missing < 5 else "⚠️" if missing < 20 else "❌"
                    print(f"  {status} HY Spread | {hy_df['date'].min().date()} to {hy_df['date'].max().date()} | {missing:5.1f}% missing")
                    results['hy_spread'] = hy_df
            except Exception as e:
                print(f"  ❌ HY Spread | ERROR: {e}")
            
            return results
            
        except Exception as e:
            print(f"❌ Error auditing macro data: {e}")
            return {}
    
    def generate_completeness_report(self, start_date: date = date(2016, 1, 1)) -> pd.DataFrame:
        """Generate comprehensive completeness report."""
        print("\n" + "="*70)
        print("DATA COMPLETENESS REPORT")
        print("="*70)
        
        # Get all data
        ibkr_data = self.audit_ibkr_tickers()
        yield_data = self.audit_yield_data()
        macro_data = self.audit_macro_data()
        
        # Create date range
        date_range = pd.date_range(start=start_date, end=date.today(), freq='D')
        date_range = date_range[date_range.weekday < 5]  # Business days only
        
        # Build completeness matrix
        completeness_data = []
        
        # IBKR tickers
        if 'equity_etfs' in ibkr_data:
            for _, row in ibkr_data['equity_etfs'].iterrows():
                completeness_data.append({
                    'category': 'Equity ETF',
                    'symbol': row['symbol'],
                    'first_date': row['first_date'],
                    'last_date': row['last_date'],
                    'row_count': row['row_count'],
                    'completeness_pct': (row['unique_dates'] / 
                                       ((row['last_date'] - row['first_date']).days + 1) * 100),
                })
        
        if 'sector_etfs' in ibkr_data:
            for _, row in ibkr_data['sector_etfs'].iterrows():
                completeness_data.append({
                    'category': 'Sector ETF',
                    'symbol': row['symbol'],
                    'first_date': row['first_date'],
                    'last_date': row['last_date'],
                    'row_count': row['row_count'],
                    'completeness_pct': (row['unique_dates'] / 
                                       ((row['last_date'] - row['first_date']).days + 1) * 100),
                })
        
        if 'bond_etfs' in ibkr_data:
            for _, row in ibkr_data['bond_etfs'].iterrows():
                completeness_data.append({
                    'category': 'Bond ETF',
                    'symbol': row['symbol'],
                    'first_date': row['first_date'],
                    'last_date': row['last_date'],
                    'row_count': row['row_count'],
                    'completeness_pct': (row['unique_dates'] / 
                                       ((row['last_date'] - row['first_date']).days + 1) * 100),
                })
        
        # Yields
        for name, df in yield_data.items():
            if isinstance(df, pd.DataFrame) and 'date' in df.columns:
                first_date = df['date'].min()
                last_date = df['date'].max()
                value_col = [c for c in df.columns if c != 'date'][0] if len(df.columns) > 1 else None
                if value_col:
                    missing_pct = df[value_col].isna().sum() / len(df) * 100
                    completeness_data.append({
                        'category': 'Yield',
                        'symbol': name,
                        'first_date': first_date,
                        'last_date': last_date,
                        'row_count': len(df),
                        'completeness_pct': 100 - missing_pct,
                    })
        
        # Macro
        for name, df in macro_data.items():
            if isinstance(df, pd.DataFrame) and 'date' in df.columns:
                first_date = df['date'].min()
                last_date = df['date'].max()
                value_col = [c for c in df.columns if c != 'date'][0] if len(df.columns) > 1 else None
                if value_col:
                    missing_pct = df[value_col].isna().sum() / len(df) * 100
                    completeness_data.append({
                        'category': 'Macro',
                        'symbol': name,
                        'first_date': first_date,
                        'last_date': last_date,
                        'row_count': len(df),
                        'completeness_pct': 100 - missing_pct,
                    })
        
        report_df = pd.DataFrame(completeness_data)
        
        if len(report_df) > 0:
            print(f"\n📊 COMPLETENESS SUMMARY:")
            print(f"  Total data sources: {len(report_df)}")
            print(f"\n  By Category:")
            for cat in report_df['category'].unique():
                cat_df = report_df[report_df['category'] == cat]
                avg_completeness = cat_df['completeness_pct'].mean()
                print(f"    {cat:15s}: {len(cat_df):2d} sources, {avg_completeness:5.1f}% avg completeness")
            
            print(f"\n  ⚠️  LOW COMPLETENESS (<80%):")
            low_complete = report_df[report_df['completeness_pct'] < 80]
            if len(low_complete) > 0:
                for _, row in low_complete.iterrows():
                    print(f"    {row['category']:15s} {row['symbol']:15s}: {row['completeness_pct']:5.1f}%")
            else:
                print("    None!")
        
        return report_df
    
    def save_inventory(self, output_path: Path = Path("data/market_data_inventory.csv")):
        """Save inventory to CSV."""
        report_df = self.generate_completeness_report()
        
        if len(report_df) > 0:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            report_df.to_csv(output_path, index=False)
            print(f"\n✅ Inventory saved to: {output_path}")
        else:
            print("\n⚠️  No data to save")


def main():
    """Run complete market data inventory."""
    print("="*70)
    print("MARKET DATA INVENTORY & COMPLETENESS AUDIT")
    print("="*70)
    print("\nThis audit will:")
    print("  1. List all IBKR tickers (ETFs, sectors, bonds, commodities)")
    print("  2. List all yield data sources (FRED)")
    print("  3. List all macro data sources")
    print("  4. Check intraday availability")
    print("  5. Generate completeness report")
    print()
    
    inventory = MarketDataInventory()
    
    # Run audits
    ibkr_data = inventory.audit_ibkr_tickers()
    yield_data = inventory.audit_yield_data()
    macro_data = inventory.audit_macro_data()
    
    # Generate report
    report_df = inventory.generate_completeness_report()
    
    # Save
    inventory.save_inventory()
    
    print("\n" + "="*70)
    print("AUDIT COMPLETE")
    print("="*70)
    print("\nNext steps:")
    print("  1. Review completeness report")
    print("  2. Identify missing data gaps")
    print("  3. Prioritize data collection for low-completeness sources")
    print("  4. Set up automated data validation")


if __name__ == "__main__":
    main()


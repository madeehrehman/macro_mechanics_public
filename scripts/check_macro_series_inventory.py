"""
Enhanced Macro Series Inventory Checker

Lists all macro series in the database and identifies their data frequency
(daily, weekly, monthly, quarterly, etc.)
"""

from macro_mechanics.config import Config
from macro_mechanics.database.session import marketdata_session_scope
from macro_mechanics.database.models import MacroSeriesValue
from datetime import datetime, timedelta
from collections import Counter
import pandas as pd
from loguru import logger

def identify_frequency(timestamps):
    """
    Identify the frequency of a time series by analyzing gaps between timestamps.
    
    Returns:
        str: Frequency label (e.g., 'Daily', 'Weekly', 'Monthly', 'Quarterly', 'Irregular')
    """
    if len(timestamps) < 2:
        return "Insufficient data"
    
    # Calculate gaps between consecutive timestamps
    gaps = []
    for i in range(1, len(timestamps)):
        gap = (timestamps[i] - timestamps[i-1]).days
        gaps.append(gap)
    
    if not gaps:
        return "Insufficient data"
    
    # Calculate statistics
    avg_gap = sum(gaps) / len(gaps)
    min_gap = min(gaps)
    max_gap = max(gaps)
    
    # Count gaps in different ranges
    daily_gaps = sum(1 for g in gaps if 1 <= g <= 3)  # Allow 1-3 days (weekends)
    weekly_gaps = sum(1 for g in gaps if 5 <= g <= 9)  # Allow 5-9 days
    monthly_gaps = sum(1 for g in gaps if 28 <= g <= 31)  # Monthly
    quarterly_gaps = sum(1 for g in gaps if 88 <= g <= 93)  # Quarterly
    annual_gaps = sum(1 for g in gaps if 360 <= g <= 370)  # Annual
    
    total_gaps = len(gaps)
    
    # Classify based on percentage of gaps in each category
    daily_pct = (daily_gaps / total_gaps) * 100
    weekly_pct = (weekly_gaps / total_gaps) * 100
    monthly_pct = (monthly_gaps / total_gaps) * 100
    quarterly_pct = (quarterly_gaps / total_gaps) * 100
    annual_pct = (annual_gaps / total_gaps) * 100
    
    # Classification logic (prioritize more specific frequencies)
    if quarterly_pct > 70:
        return "Quarterly"
    elif annual_pct > 70:
        return "Annual"
    elif monthly_pct > 60:
        return "Monthly"
    elif weekly_pct > 60:
        return "Weekly"
    elif daily_pct > 70:
        return "Daily"
    elif daily_pct > 50:
        # Mostly daily but with some gaps
        return "Daily (with gaps)"
    elif avg_gap <= 3:
        # Very frequent updates (multiple per day or sub-daily)
        return "Intraday/Multiple per day"
    elif 25 <= avg_gap <= 35:
        # Around monthly
        return "Monthly (~30 days)"
    elif 85 <= avg_gap <= 95:
        # Around quarterly
        return "Quarterly (~90 days)"
    elif 360 <= avg_gap <= 370:
        # Around annual
        return "Annual (~365 days)"
    else:
        # Irregular or mixed frequency
        return f"Irregular (avg {avg_gap:.1f}d)"


def analyze_series_frequency(session, series_id):
    """Analyze the frequency of a specific series."""
    rows = (
        session.query(MacroSeriesValue.timestamp)
        .filter(MacroSeriesValue.series_id == series_id)
        .order_by(MacroSeriesValue.timestamp)
        .all()
    )
    
    if not rows:
        return None
    
    timestamps = [r.timestamp for r in rows]
    frequency = identify_frequency(timestamps)
    
    # Calculate additional stats
    gaps = [(timestamps[i] - timestamps[i-1]).days for i in range(1, len(timestamps))]
    avg_gap = sum(gaps) / len(gaps) if gaps else 0
    min_gap = min(gaps) if gaps else 0
    max_gap = max(gaps) if gaps else 0
    
    return {
        'frequency': frequency,
        'avg_gap_days': round(avg_gap, 1),
        'min_gap_days': min_gap,
        'max_gap_days': max_gap,
        'total_points': len(timestamps),
        'first_date': timestamps[0],
        'last_date': timestamps[-1],
    }


def main():
    """Main function to analyze all macro series."""
    config = Config()
    
    print("=" * 80)
    print("ENHANCED MACRO SERIES INVENTORY")
    print("=" * 80)
    
    with marketdata_session_scope(config.database) as session:
        # Get all unique series
        results = (
            session.query(
                MacroSeriesValue.series_id,
                MacroSeriesValue.series_name,
            )
            .distinct()
            .order_by(MacroSeriesValue.series_id)
            .all()
        )
        
        if not results:
            print("[ERROR] No macro series found in database!")
            return
        
        print(f"\n[OK] Found {len(results)} unique series\n")
        
        # Analyze each series
        series_data = []
        for series_id, series_name in results:
            analysis = analyze_series_frequency(session, series_id)
            if analysis:
                series_data.append({
                    'series_id': series_id,
                    'series_name': series_name,
                    **analysis
                })
        
        # Sort by frequency type, then by series_id
        frequency_order = {'Daily': 1, 'Weekly': 2, 'Monthly': 3, 'Quarterly': 4, 'Annual': 5, 'Irregular': 6}
        series_data.sort(key=lambda x: (
            frequency_order.get(x['frequency'].split()[0], 99),
            x['series_id']
        ))
        
        # Group by frequency
        print("=" * 80)
        print("SERIES BY FREQUENCY")
        print("=" * 80)
        
        current_freq = None
        for item in series_data:
            if item['frequency'] != current_freq:
                if current_freq is not None:
                    print()  # Blank line between frequency groups
                print(f"\n[{item['frequency']}] ({sum(1 for s in series_data if s['frequency'] == item['frequency'])} series)")
                print("-" * 80)
                current_freq = item['frequency']
            
            date_range = f"{item['first_date'].date()} to {item['last_date'].date()}"
            gap_info = f"avg={item['avg_gap_days']:.1f}d"
            if item['min_gap_days'] != item['max_gap_days']:
                gap_info += f" (range: {item['min_gap_days']}-{item['max_gap_days']}d)"
            
            print(f"  {item['series_id']:20s} -> {item['series_name']:40s}")
            print(f"    {item['total_points']:6d} points | {date_range:35s} | {gap_info}")
        
        # Summary statistics
        print("\n" + "=" * 80)
        print("FREQUENCY SUMMARY")
        print("=" * 80)
        
        freq_counter = Counter([s['frequency'] for s in series_data])
        for freq, count in freq_counter.most_common():
            print(f"  {freq:20s}: {count:3d} series")
        
        # Show some examples of irregular series
        irregular = [s for s in series_data if s['frequency'] == 'Irregular']
        if irregular:
            print(f"\n[NOTE] Found {len(irregular)} irregular series (may have gaps or mixed frequencies):")
            for item in irregular[:10]:  # Show first 10
                print(f"  - {item['series_id']:20s}: {item['series_name']}")
            if len(irregular) > 10:
                print(f"  ... and {len(irregular) - 10} more")
        
        # Check for specific series of interest
        print("\n" + "=" * 80)
        print("KEY SERIES CHECK")
        print("=" * 80)
        
        key_series = {
            'FEDFUNDS': 'Fed Funds Rate (Monthly)',
            'DFF': 'Fed Funds Rate (Daily)',
            'GS10': '10Y Yield (Monthly)',
            'DGS10': '10Y Yield (Daily)',
            'DGS2': '2Y Yield (Daily)',
            'CPIAUCSL': 'CPI Headline (Monthly)',
            'CPILFESL': 'CPI Core (Monthly)',
        }
        
        for series_id, description in key_series.items():
            found = [s for s in series_data if s['series_id'] == series_id]
            if found:
                item = found[0]
                print(f"[FOUND] {series_id:10s} ({description:30s})")
                print(f"   Frequency: {item['frequency']}")
                print(f"   Date Range: {item['first_date'].date()} to {item['last_date'].date()}")
                print(f"   Points: {item['total_points']}")
            else:
                print(f"[NOT FOUND] {series_id:10s} ({description:30s})")


if __name__ == '__main__':
    main()


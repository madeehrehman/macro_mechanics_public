"""Quick test to check if yfinance is unblocked."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

try:
    import yfinance as yf
    
    print("Testing yfinance...")
    print("-" * 50)
    
    # Try fetching a simple ticker
    tlt = yf.Ticker("TLT")
    df = tlt.history(period="1d")
    
    if not df.empty:
        print("✅ SUCCESS: yfinance is working!")
        print(f"   Fetched {len(df)} records for TLT")
        print(f"   Latest date: {df.index[-1]}")
    else:
        print("⚠️  WARNING: yfinance returned empty data")
        
except yf.exceptions.YFRateLimitError:
    print("[RATE LIMITED] Yahoo Finance is still blocking your IP")
    print("   Wait another 10-30 minutes and try again")
except Exception as e:
    print(f"[ERROR] {type(e).__name__}: {e}")


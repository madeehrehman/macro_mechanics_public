# Data Architecture Overview

## Unified Data Ingestion (Backend)

**Single Data Fetch Process**: `UnifiedDataFetcher`

The `src/macro_mechanics/data_ingestion/unified_fetcher.py` provides a **unified data ingestion process** that:

1. **Fetches ALL raw data from external sources**:
   - FRED API (all series needed by all features)
   - Yahoo Finance (MOVE, VIX, SPY, TLT, Treasury yields)
   - Shiller P/E data

2. **Stores everything in PostgreSQL**:
   - All data goes into `macro_series_value` table (and related tables)
   - Single source of truth for raw market data

3. **Can be triggered**:
   - At startup (if `REFRESH_DATA_ON_STARTUP=true`) - fetches last 30 days
   - Via API: `POST /api/data-ingestion/refresh?days_back=3650`
   - Manually via scripts

## Component-Specific API Endpoints (Backend)

Each dashboard component has its **own API endpoint** that reads from the database:

### 1. **Economic Plumbing** (`/api/economic-plumbing/analysis`)
- Uses: `EconomicPlumbingAnalyzer`
- Reads from: Database (FRED series for PALS metrics)
- Cache: 5 minutes
- Processes: Productivity, Asset Integrity, Liquidity, Solvency data

### 2. **Wealth Effect** (`/api/wealth-effect/analysis`)
- Uses: `WealthEffectAnalyzer`
- Reads from: Database (FRED series, market data)
- Cache: 2 hours
- Processes: Household wealth, equity risk premium, MOVE/TLT correlations

### 3. **Yield Curve** (`/api/yield-curve/analysis`)
- Uses: `YieldCurveDataProvider`
- Reads from: Database (Treasury yield series)
- Cache: Per-request (no explicit cache)
- Processes: Yield curve shape, spreads, surface data

### 4. **Money Supply** (`/api/money-supply/analysis`)
- Uses: `MoneySupplyAnalyzer`
- Reads from: Database (FRED M2, velocity, Fed balance sheet)
- Cache: 2 hours
- Processes: M2, velocity, net liquidity, money multiplier

### 5. **Market Regimes (Rule-Based)** (`/api/regime/current`, `/api/regime/chart-data`)
- Uses: Precomputed regime data from `rule_based_regimes` table
- Reads from: Database (precomputed regimes + market data)
- Cache: In-memory cache (2 hours), precomputed at startup
- Updates: Incremental updates at startup for new days

### 6. **RL Market Regimes** (`/api/rl-regime/current`, `/api/rl-regime/chart-data`)
- Uses: Precomputed RL regime data from `rl_regimes` table
- Reads from: Database (precomputed ML-based regimes)
- Cache: In-memory cache (1-2 hours), precomputed at startup
- Updates: Incremental updates at startup

## Frontend Data Fetching

Each React component fetches data **separately** via its own API endpoint:

- `EconomicPlumbing.tsx` → `/api/economic-plumbing/analysis`
- `WealthEffect.tsx` → `/api/wealth-effect/analysis`
- `YieldCurve.tsx` → `/api/yield-curve/analysis`
- `MoneySupply.tsx` → `/api/money-supply/analysis`
- `LiquidityMap.tsx` → `/api/regime/current`, `/api/regime/chart-data`
- `RLMarketRegimes.tsx` → `/api/rl-regime/current`, `/api/rl-regime/chart-data`

## Summary

✅ **Unified Data Ingestion**: Single `UnifiedDataFetcher` populates all raw data tables

📊 **Separate API Endpoints**: Each component has its own analyzer/data provider that reads from the database separately
   - **This is by design** - provides separation of concerns, independent caching, and optimized queries per component
   - Not a problem - each endpoint queries the shared database but performs component-specific analysis

✅ **Shared Database**: All components read from the same PostgreSQL database (`macro_series_value` table)

✅ **Caching**: Each endpoint has its own cache (5 min to 2 hours depending on data volatility)

✅ **Precomputed Data**: Regime classifications are precomputed and stored in separate tables for fast access

## Data Flow

```
External Sources (FRED, Yahoo Finance, Shiller)
    ↓
UnifiedDataFetcher.fetch_all()
    ↓
PostgreSQL Database (macro_series_value table + precomputed tables)
    ↓
    ├─→ EconomicPlumbingAnalyzer → /api/economic-plumbing/analysis
    ├─→ WealthEffectAnalyzer → /api/wealth-effect/analysis
    ├─→ YieldCurveDataProvider → /api/yield-curve/analysis
    ├─→ MoneySupplyAnalyzer → /api/money-supply/analysis
    ├─→ Precomputed Regimes → /api/regime/*
    └─→ Precomputed RL Regimes → /api/rl-regime/*
    ↓
Frontend Components (React Query)
```


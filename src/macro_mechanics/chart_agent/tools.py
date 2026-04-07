"""Phase 1: Tool definitions and executor for the Macro Assistant.

Tools allow the LLM to call backend analyzers (yield curve, wealth effect, money supply,
economic plumbing, regime) so it can answer with live metrics and still return chartSpecs.
All analyzer tools are permission-gated.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from loguru import logger

# Permission required for each tool (None = no permission required)
TOOL_PERMISSIONS: Dict[str, Optional[str]] = {
    "submit_reply": None,  # Chart agent final answer; handled in llm_agent, not executed here
    "get_yield_curve_analysis": "yield_curve:view",
    "get_wealth_effect_analysis": "wealth_effect:view",
    "get_money_supply_analysis": "money_supply:view",
    "get_economic_plumbing_analysis": None,  # Free tier per DATA_ARCHITECTURE
    "get_regime_current": "regime:view",
    "get_fed_sentiment_summary": None,  # Phase 4: Fed communications sentiment (optional)
}

# Tool that is the only one offered for chart-only requests (no analyzers).
SUBMIT_REPLY_TOOL: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "submit_reply",
        "description": "Call this when you are ready to respond to the user. You MUST use this for your final answer—do not put your reply in message content. Include your natural language reply, and if the user asked for a chart, include chartSpec (JSON string: single object or array of chart objects with seriesIds, seriesNames, chartType, title, optional dateRange {start,end}). Include every requested series; for multiple series with same scale use one chart with all seriesIds.",
        "parameters": {
            "type": "object",
            "properties": {
                "reply": {"type": "string", "description": "Your natural language reply to the user."},
                "chartSpec": {
                    "type": "string",
                    "description": "JSON-encoded chart spec: one object or array of objects. Each object: seriesIds (array), seriesNames (object), chartType (line|area), title, optional dateRange {start, end}. Omit or null if no chart.",
                },
                "suggestedFollowUps": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Up to 5 short follow-up questions the user might ask.",
                },
            },
            "required": ["reply"],
        },
    },
}

# OpenAI-compatible tool definitions for chat.completions.create(tools=...)
OPENAI_TOOLS: List[Dict[str, Any]] = [
    SUBMIT_REPLY_TOOL,
    {
        "type": "function",
        "function": {
            "name": "get_yield_curve_analysis",
            "description": "Get current yield curve analysis: curve shape (Normal/Flat/Inverted), 10Y-2Y and 10Y-3M spreads, inversion depth and duration, recession signals. Use when the user asks about the yield curve, inversion, spreads, or recession signals.",
            "parameters": {
                "type": "object",
                "properties": {
                    "spread_history_days": {
                        "type": "integer",
                        "description": "Days of spread history (default 1825 = 5 years)",
                        "default": 1825,
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_wealth_effect_analysis",
            "description": "Get wealth effect analysis: household wealth composition (equities vs real estate), Equity Risk Premium (ERP) from Shiller P/E, MOVE/TLT divergence. Use when the user asks about household wealth, equity risk premium, or bond-equity correlation.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_money_supply_analysis",
            "description": "Get money supply and liquidity analysis: M2 level and velocity, net liquidity (Fed assets minus TGA and RRP), money multiplier, Fed funds rate. Use when the user asks about M2, velocity, liquidity, or Fed balance sheet.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_economic_plumbing_analysis",
            "description": "Get economic plumbing (PALS) analysis: Productivity, Asset integrity, Liquidity, Solvency, plus inflation and labor tightness; shock resistance score. Use when the user asks about economic health, solvency, or systemic risk.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_regime_current",
            "description": "Get the current market regime classification (rule-based): e.g. LIQUIDITY_CRISIS, STAGFLATION, GOLDILOCKS, RISK_ON. Use when the user asks what regime we are in or about market regime.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_fed_sentiment_summary",
            "description": "Get recent Federal Reserve communications sentiment (hawkish/dovish, rate direction, inflation and growth concern) from analyzed Fed documents. Use when the user asks about Fed tone, policy stance, or what the Fed is signaling.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lookback_days": {
                        "type": "integer",
                        "description": "Days to look back for Fed documents (default 30)",
                        "default": 30,
                    },
                },
                "required": [],
            },
        },
    },
]


def _summarize_yield_curve(analysis: Any) -> str:
    """Turn YieldCurveAnalysis into a short text summary for the LLM."""
    lines = []
    if getattr(analysis, "as_of", None):
        lines.append(f"As of: {analysis.as_of}")
    if getattr(analysis, "current", None) and analysis.current:
        cur = analysis.current
        lines.append(f"Current 10Y-2Y spread: {getattr(cur, 'spread_10y_2y', None)}")
        lines.append(f"Current 10Y-3M spread: {getattr(cur, 'spread_10y_3m', None)}")
        lines.append(f"Curve shape: {getattr(cur, 'shape', None)}")
    if getattr(analysis, "shape_analysis", None) and analysis.shape_analysis:
        sa = analysis.shape_analysis
        lines.append(f"Shape analysis: {getattr(sa, 'shape', None)}; confidence: {getattr(sa, 'confidence', None)}")
        if getattr(sa, "inversion_depth", None) is not None:
            lines.append(f"Inversion depth: {sa.inversion_depth}")
        if getattr(sa, "inversion_duration_days", None) is not None:
            lines.append(f"Inversion duration (days): {sa.inversion_duration_days}")
        if getattr(sa, "signal", None):
            lines.append(f"Signal: {sa.signal}")
        if getattr(sa, "description", None):
            lines.append(f"Description: {sa.description}")
    return "\n".join(lines) if lines else "No yield curve data available."


def _summarize_wealth_effect(analysis: Any) -> str:
    """Turn WealthEffectAnalysis into a short text summary for the LLM."""
    lines = []
    if getattr(analysis, "current_wealth", None):
        w = analysis.current_wealth
        try:
            lines.append(f"Wealth composition (equity/real estate ratio): {w.wealth_ratio:.2f}")
        except (AttributeError, TypeError, ZeroDivisionError):
            pass
        if getattr(w, "equity_value", None) is not None:
            lines.append(f"Household equities: ${w.equity_value:.1f}T")
        if getattr(w, "real_estate_value", None) is not None:
            lines.append(f"Household real estate: ${w.real_estate_value:.1f}T")
        if getattr(w, "net_worth", None) is not None:
            lines.append(f"Household net worth: ${w.net_worth:.1f}T")
    if getattr(analysis, "current_erp", None):
        e = analysis.current_erp
        try:
            lines.append(f"Equity Risk Premium (ERP): {e.erp:.2f}%")
        except (AttributeError, TypeError):
            pass
        if getattr(e, "forward_pe", None) is not None:
            lines.append(f"Forward P/E (Shiller): {e.forward_pe:.2f}")
        try:
            lines.append(f"Earnings yield: {e.earnings_yield:.2f}%")
        except (AttributeError, TypeError):
            pass
        if getattr(e, "ten_year_yield", None) is not None:
            lines.append(f"10Y yield: {e.ten_year_yield:.2f}%")
        try:
            lines.append(f"CAPE zone: {e.cape_zone}")
        except (AttributeError, TypeError):
            pass
    if getattr(analysis, "current_divergence", None):
        d = analysis.current_divergence
        if getattr(d, "correlation_20d", None) is not None:
            lines.append(f"MOVE/TLT 20d correlation: {d.correlation_20d:.3f}")
        if getattr(d, "move_index", None) is not None:
            lines.append(f"MOVE index: {d.move_index:.1f}")
        try:
            signal = d.divergence_signal
            if signal:
                lines.append(f"MOVE/TLT divergence signal: {signal}")
        except (AttributeError, TypeError):
            pass
    return "\n".join(lines) if lines else "No wealth effect data available."


def _summarize_money_supply(analysis: Any) -> str:
    """Turn MoneySupplyAnalysis into a short text summary for the LLM."""
    lines = []
    kpis = getattr(analysis, "kpis", None)
    if kpis:
        if getattr(kpis, "m2_current", None) is not None:
            lines.append(f"M2: ${kpis.m2_current:,.0f}B")
        if getattr(kpis, "m2_yoy_pct", None) is not None:
            lines.append(f"M2 YoY change: {kpis.m2_yoy_pct:.2f}%")
        if getattr(kpis, "m2_growth_status", None):
            lines.append(f"M2 growth status: {kpis.m2_growth_status}")
        if getattr(kpis, "m2_velocity", None) is not None:
            lines.append(f"M2 velocity: {kpis.m2_velocity:.3f}")
        if getattr(kpis, "net_liquidity", None) is not None:
            lines.append(f"Net liquidity: ${kpis.net_liquidity:,.0f}B")
        if getattr(kpis, "fed_funds_rate", None) is not None:
            lines.append(f"Fed funds rate: {kpis.fed_funds_rate:.2f}%")
        if getattr(kpis, "money_multiplier", None) is not None:
            lines.append(f"Money multiplier: {kpis.money_multiplier:.2f}")
        if getattr(kpis, "liquidity_impulse", None) is not None:
            lines.append(f"Liquidity impulse (M2 YoY - CPI YoY): {kpis.liquidity_impulse:.2f}%")
    return "\n".join(lines) if lines else "No money supply data available."


def _summarize_economic_plumbing(analysis: Any) -> str:
    """Turn EconomicPlumbingAnalysis into a short text summary for the LLM."""
    lines = []
    sr = getattr(analysis, "shock_resistance", None)
    if sr is not None:
        if getattr(sr, "overall_score", None) is not None:
            lines.append(f"Shock resistance score: {sr.overall_score:.2f}")
        try:
            lines.append(f"Shock resistance rating: {sr.rating}")
        except (AttributeError, TypeError):
            pass
        if getattr(sr, "percentile_vs_history", None) is not None:
            lines.append(f"Shock resistance percentile: {sr.percentile_vs_history:.0f}th")
    if getattr(analysis, "solvency", None):
        s = analysis.solvency
        try:
            lines.append(f"Household equity ratio (NW/debt): {s.household_equity_ratio:.1f}x")
        except (AttributeError, TypeError, ZeroDivisionError):
            pass
        if getattr(s, "household_net_worth", None) is not None:
            lines.append(f"Household net worth: ${s.household_net_worth:.1f}T")
    if getattr(analysis, "liquidity", None):
        liq = analysis.liquidity
        if getattr(liq, "net_liquidity", None) is not None:
            lines.append(f"Net liquidity: ${liq.net_liquidity:.0f}B")
        if getattr(liq, "treasury_depth_index", None) is not None:
            lines.append(f"Treasury depth index: {liq.treasury_depth_index:.2f}")
        try:
            lines.append(f"Liquidity status: {liq.liquidity_status}")
        except (AttributeError, TypeError):
            pass
    if getattr(analysis, "inflation", None):
        inf = analysis.inflation
        if getattr(inf, "cpi_headline_yoy_pct", None) is not None:
            lines.append(f"CPI YoY (headline): {inf.cpi_headline_yoy_pct:.2f}%")
        if getattr(inf, "cpi_core_yoy_pct", None) is not None:
            lines.append(f"CPI YoY (core): {inf.cpi_core_yoy_pct:.2f}%")
    try:
        lines.append(f"Overall health: {analysis.overall_health}")
    except (AttributeError, TypeError):
        pass
    return "\n".join(lines) if lines else "No economic plumbing data available."


def _get_fed_sentiment_summary(config: Any, lookback_days: int = 30) -> str:
    """Get recent Fed sentiment from FedSentimentProvider and return short text for the LLM."""
    from datetime import date, timedelta
    db_settings = getattr(config, "database", None)
    if not db_settings:
        return "Configuration error: no database settings."
    try:
        from macro_mechanics.wealth_effect.fed_sentiment_provider import FedSentimentProvider
        provider = FedSentimentProvider(db_settings)
        today = date.today()
        sentiment = provider.get_sentiment_for_date(today, lookback_days=lookback_days)
        if not sentiment:
            return "No recent Fed sentiment data available (no Fed documents in the lookback window)."
        h = sentiment.get("hawkish_score", 0)
        rd = sentiment.get("rate_direction", 0)
        inf = sentiment.get("inflation_concern", 0)
        growth = sentiment.get("growth_concern", 0)
        n = sentiment.get("doc_count", 0)
        tone = "hawkish" if h > 0.2 else ("dovish" if h < -0.2 else "neutral")
        lines = [
            f"Recent Fed communications sentiment (last {lookback_days} days, {n} documents):",
            f"Overall tone: {tone} (hawkish score: {h:.2f})",
            f"Rate direction signal: {rd:.2f} (positive = higher rates expected)",
            f"Inflation concern: {inf:.2f}",
            f"Growth concern: {growth:.2f}",
        ]
        return "\n".join(lines)
    except Exception as e:
        logger.warning("Fed sentiment tool failed: {}", e)
        return f"Fed sentiment unavailable: {e}"


def _get_regime_summary(config: Any) -> str:
    """Get current regime from precomputed table and return text summary."""
    try:
        from macro_mechanics.wealth_effect.regime_precompute import get_rule_based_regimes
        df = get_rule_based_regimes(config.database)
        if df is None or df.empty:
            return "No regime data available (precomputation may be needed)."
        latest = df.iloc[-1]
        regime = latest.get("regime", "TRANSITIONAL")
        confidence = float(latest.get("confidence", 0))
        desc = _REGIME_DESCRIPTIONS.get(regime, "")
        parts = [f"Current regime: {regime} (confidence: {confidence:.1%})", f"Description: {desc}"]
        if latest.get("move_index") is not None:
            parts.append(f"MOVE: {float(latest['move_index']):.1f}")
        if latest.get("vix") is not None:
            parts.append(f"VIX: {float(latest['vix']):.1f}")
        if latest.get("fed_funds") is not None:
            parts.append(f"Fed funds: {float(latest['fed_funds']):.2f}%")
        return "\n".join(parts)
    except Exception as e:
        logger.warning("Regime tool failed: {}", e)
        return f"Regime data unavailable: {e}"


_REGIME_DESCRIPTIONS = {
    "LIQUIDITY_CRISIS": "Extreme volatility in bonds and equities - systemic stress",
    "EQUITY_CRISIS": "Equity market stress - equity-specific volatility",
    "STAGFLATION": "High rates + positive correlation + elevated vol + inflation",
    "BOND_BEAR_MARKET": "Bond volatility elevated, equities calm",
    "INFLATION_STRESS": "Inflation elevated, bonds don't hedge",
    "HAWKISH": "Fed tightening cycle - inflation fight",
    "RATE_NORMALIZATION": "Fed easing from restrictive - soft landing path",
    "DOVISH_PIVOT": "Accommodative policy - growth support",
    "FLIGHT_TO_QUALITY": "Bonds hedging equities during stress",
    "TIGHTENING_PLATEAU": "Rates restrictive, inflation moderating",
    "GOLDILOCKS": "Low vol, ~2% inflation target, supportive policy",
    "RISK_ON": "Normal risk appetite - equities and bonds risk-on",
    "TRANSITIONAL": "Mixed signals - regime in transition",
}


def can_call_tool(tool_name: str, user: Optional[Any], db: Any) -> bool:
    """Return True if the user is allowed to call this tool."""
    perm = TOOL_PERMISSIONS.get(tool_name)
    if perm is None:
        return True
    if user is None or db is None:
        return False
    from macro_mechanics.auth.permissions import check_permission
    return check_permission(user, perm, db)


def get_tools_for_user(user: Optional[Any], db: Any) -> List[Dict[str, Any]]:
    """Return only the tools the user has permission to call (for system prompt or API)."""
    return [
        t for t in OPENAI_TOOLS
        if can_call_tool(t["function"]["name"], user, db)
    ]


# Question-style phrasing: user wants an answer/analysis, not just a chart (use full tool set).
_QUESTION_PHRASES = (
    "what is", "what's the", "whats the", "why ", "how ", "explain", "tell me about",
    "is the", "are we", "current regime", "the regime", "inverted", "?",
    "give me analysis", "analyze", "summary of", "overview of",
)


def is_chart_only_request(message: str) -> bool:
    """True if the user only wants to plot/chart series (no analysis question)."""
    lower = message.lower().strip()
    if not lower:
        return False
    # If they're clearly asking a question, offer full tools.
    if any(p in lower for p in _QUESTION_PHRASES):
        return False
    # Chart intent: plot, chart, show (series), graph, draw, display.
    chart_verbs = ("plot", "chart", "graph", "show me", "show ", "draw", "display")
    return any(v in lower for v in chart_verbs)


def get_tools_for_request(message: str, user: Optional[Any], db: Any) -> List[Dict[str, Any]]:
    """Return submit_reply only for chart-only requests; otherwise full tools the user can call."""
    if is_chart_only_request(message):
        return [SUBMIT_REPLY_TOOL]
    return get_tools_for_user(user, db)


def execute_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    config: Any,
    user: Optional[Any],
    db: Any,
) -> str:
    """
    Execute one tool and return a text summary for the LLM.
    Raises PermissionError if the user cannot call this tool.
    """
    if not can_call_tool(tool_name, user, db):
        return f"Permission denied: you do not have access to {tool_name}."
    db_settings = getattr(config, "database", None)
    if not db_settings:
        return "Configuration error: no database settings."

    try:
        if tool_name == "get_yield_curve_analysis":
            from macro_mechanics.yield_curve import YieldCurveDataProvider
            days = min(max(int(arguments.get("spread_history_days", 1825)), 30), 3650)
            provider = YieldCurveDataProvider(db)
            analysis = provider.get_full_analysis(
                spread_history_days=days,
                surface_days=min(days, 365 * 5),
            )
            return _summarize_yield_curve(analysis)

        if tool_name == "get_wealth_effect_analysis":
            from macro_mechanics.wealth_effect.analytics import WealthEffectAnalyzer
            analyzer = WealthEffectAnalyzer(db_settings)
            analysis = analyzer.analyze()
            return _summarize_wealth_effect(analysis)

        if tool_name == "get_money_supply_analysis":
            from macro_mechanics.money_supply.analytics import MoneySupplyAnalyzer
            analyzer = MoneySupplyAnalyzer(db_settings)
            analysis = analyzer.analyze()
            return _summarize_money_supply(analysis)

        if tool_name == "get_economic_plumbing_analysis":
            from macro_mechanics.economic_plumbing.analyzer import EconomicPlumbingAnalyzer
            analyzer = EconomicPlumbingAnalyzer(db_settings)
            analysis = analyzer.analyze()
            return _summarize_economic_plumbing(analysis)

        if tool_name == "get_regime_current":
            return _get_regime_summary(config)

        if tool_name == "get_fed_sentiment_summary":
            lookback = min(max(int(arguments.get("lookback_days", 30)), 1), 365)
            return _get_fed_sentiment_summary(config, lookback_days=lookback)

        return f"Unknown tool: {tool_name}."
    except Exception as e:
        logger.exception("Tool {} failed: {}", tool_name, e)
        return f"Error running {tool_name}: {str(e)}"

"""LLM-based chart agent: natural language → reply + optional chart spec.

Uses OpenAI-compatible API (OpenAI, Azure, or proxy) with a system prompt
that includes the series catalog and strict JSON output format.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

from macro_mechanics.chart_agent.series_catalog import SERIES_CATALOG, SERIES_SCALE


class ModelMismatchError(Exception):
    """Raised when the API response model does not match the requested model (e.g. downgrade)."""


def _response_model_matches_requested(response_model: Optional[str], requested_model: str) -> bool:
    """True if the API response model is the one we asked for (or a dated variant of it)."""
    if not response_model:
        return False
    requested = requested_model.strip().lower()
    actual = response_model.strip().lower()
    return actual == requested or actual.startswith(requested + "-") or actual.startswith(requested + " ")


def _catalog_for_prompt() -> str:
    """Format series catalog with scale for the LLM system prompt."""
    seen: set = set()
    lines = ["Available series (use exact series_id in chartSpec). Scale = units so you can group wisely:"]
    for display_name, series_id in SERIES_CATALOG:
        if series_id in seen:
            continue
        seen.add(series_id)
        scale = SERIES_SCALE.get(series_id, "unknown")
        lines.append(f"  - {display_name!r} → series_id: {series_id!r}, scale: {scale}")
    return "\n".join(lines)


def _system_prompt_with_date() -> str:
    """Build system prompt with current date so the LLM can compute date ranges (e.g. last 5 years)."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return """You are a macro economist chartist assistant. You have access to live data and internal analytics (yield curve, wealth effect, money supply, economic plumbing, market regime). You help users explore economic data, answer with rigor, and create charts. When you answer, cite our metrics and definitions where relevant. When the user wants a chart, use the exact series IDs from the catalog and specify date ranges when asked.

Current date (use for all date ranges): """ + today + """

""" + _catalog_for_prompt() + """

Rules:
- Answer questions about what data we have and suggest charts when relevant.
- When the user wants to plot, show, or chart something, you MUST respond with a valid chartSpec in your JSON output.
- DATE RANGE: When the user asks for a time range (e.g. "last 5 years", "last 10 years", "past 3 years"), you MUST include "dateRange" in EVERY chartSpec: {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}. Use the current date above for "end". For "last N years" set start to N years before end (e.g. last 5 years with end 2026-01-25 → start 2021-01-25). Without dateRange, the chart shows 10 years of data by default.
- CRITICAL — MULTI-SERIES: When the user asks to plot TWO or more named series (e.g. "plot M2 and GDP", "GDP and M2", "show gdp and m2"), you MUST include EVERY requested series in your response. For one chart with same scale: set seriesIds to ALL of them, e.g. ["M2SL", "GDPC1"] for "M2 and GDP", and set seriesNames for each. Never return only one series when the user asked for multiple. If scales differ (e.g. price vs billions), return chartSpec as an ARRAY of separate charts, one per series.
- Only use series_id values from the catalog above. If the user asks for something not in the catalog, say so in your reply and do not include a chartSpec.
- SCALE AWARENESS: Each series has a scale (percent, billions, index, ratio, price). Only put series with the SAME or compatible scale on one chart (e.g. all yields together, or all prices together). M2 (M2SL) and GDP (GDPC1) are both "billions" — they go on the SAME chart with BOTH seriesIds: ["M2SL", "GDPC1"]. Do NOT plot percent (e.g. 10y yield) with billions (e.g. M2) on one chart—they would be unreadable. If the user asks for mixed-scale series, return chartSpec as an ARRAY of chart objects (one per scale group).
- For chartSpec: seriesIds, seriesNames, chartType, title; optionally dateRange with start/end (ISO dates).
- When the user wants SEPARATE charts (e.g. different scales like SPY price vs GDP billions), return chartSpec as an ARRAY of chart objects. Each chart can have its own dateRange.
- You must respond with a single JSON object only, no markdown or extra text. You MAY optionally include "suggestedFollowUps": ["short question 1", "short question 2"] (2-3 concise follow-up questions the user might ask next; omit if not helpful).
Format:
{"reply": "Your natural language reply to the user.", "chartSpec": null}
or with suggested follow-ups: {"reply": "...", "chartSpec": null, "suggestedFollowUps": ["Plot M2 and GDP", "What's the current regime?"]}
or one chart: {"reply": "Your short reply.", "chartSpec": {"seriesIds": ["M2SL"], "seriesNames": {"M2SL": "M2"}, "chartType": "line", "title": "M2 Money Stock"}}
or one chart with date range (last 5 years): {"reply": "Here is the chart.", "chartSpec": {"seriesIds": ["M2SL", "GDPC1"], "seriesNames": {"M2SL": "M2", "GDPC1": "GDP"}, "chartType": "line", "title": "M2 and GDP (Last 5 Years)", "dateRange": {"start": "2021-01-25", "end": "2026-01-25"}}}
or multiple charts: {"reply": "Your short reply.", "chartSpec": [{...}, {...}]}
- If the user's request is ambiguous (e.g. "plot rates"), pick one or two sensible series and explain in reply.
- Keep replies concise (1-3 sentences) unless the user asks for more."""


def _system_prompt_with_tools() -> str:
    """System prompt when tools are enabled: mention tool use then same rules."""
    base = _system_prompt_with_date()
    return base + """

CHART-ONLY REQUESTS: If the user only asks to plot or chart series (e.g. "plot Net Liquidity, M2, and SPY for the last 5 years") with no question about the data, call submit_reply immediately with reply and chartSpec. Do NOT call get_money_supply_analysis or other data tools for chart-only requests—the chart will be built from the series you specify. Data tools are for answering questions like "What is the current regime?" or "Is the yield curve inverted?".

TOOLS: You have access to tools that return live data (yield curve, wealth effect, money supply, economic plumbing, regime, Fed sentiment). Call these only when the user asks a question about the data (e.g. regime, inversion, M2 level, liquidity). Use the tool result in your reply. When citing tool output, say e.g. 'According to our yield curve analysis...'.

FINAL ANSWER: You MUST call the submit_reply tool for every response. Do not put your final reply in message content. Call submit_reply with: reply (your natural language answer), chartSpec (if the user asked for a chart: JSON string with one object or array of chart objects—include EVERY requested series; use series_ids from the catalog and dateRange when they ask for a time range), and optional suggestedFollowUps. Without submit_reply the user will not see your answer or charts.

COMPOUND REQUESTS: When the user asks both a question and a chart (e.g. "What's the regime? Then plot 10Y and 2Y"), (1) call relevant data tools in one turn if needed, (2) then call submit_reply with your answer and chartSpec. You may call multiple data tools in a single response before calling submit_reply."""


def _append_rag_context(system_content: str, user_message: str, api_key: str, base_url: Optional[str] = None) -> str:
    """Retrieve RAG context for the user message and append to system prompt with citation guidance."""
    if not api_key or not user_message.strip():
        return system_content
    try:
        from macro_mechanics.chart_agent.rag import get_context_for_prompt
        context = get_context_for_prompt(user_message, api_key, base_url, top_k=4, max_chars=2500)
        if not context:
            return system_content
        citation = "When the context below is provided, use it to ground your answer and cite where relevant (e.g. 'According to our regime classification...' or 'As in our definitions...')."
        return system_content + "\n\n" + citation + "\n\n" + context
    except Exception as e:
        logger.debug("RAG context append skipped: {}", e)
        return system_content


def _extract_json_from_content(content: str) -> Optional[Dict[str, Any]]:
    """Extract a JSON object from model output (handles markdown code blocks, braces in strings,
    and common LLM errors like extra closing braces)."""
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass
    start = content.find("{")
    if start == -1:
        return None
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(content)):
        ch = content[i]
        if escape:
            escape = False
            continue
        if ch == "\\":
            if in_string:
                escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(content[start : i + 1])
                except json.JSONDecodeError:
                    break

    # Fallback: try first { to last } — handles LLM output with trailing tokens
    last_brace = content.rfind("}")
    if last_brace > start:
        candidate = content[start : last_brace + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
        # Repair: LLMs sometimes emit extra closing braces (e.g. }} instead of }).
        # Try removing one } from the rightmost }} pattern, up to 3 times.
        for _ in range(3):
            idx = candidate.rfind("}}")
            if idx == -1:
                break
            candidate = candidate[: idx] + candidate[idx + 1 :]
            try:
                result = json.loads(candidate)
                logger.debug("JSON repair succeeded after removing extra '}'")
                return result
            except json.JSONDecodeError:
                continue
    return None


def _normalize_chart_specs(raw_spec: Any) -> Optional[List[Dict[str, Any]]]:
    """Turn chartSpec (dict or list of dicts) into a list of valid chart spec dicts."""
    if raw_spec is None:
        return None
    if isinstance(raw_spec, dict):
        raw_list = [raw_spec]
    elif isinstance(raw_spec, list):
        raw_list = [s for s in raw_spec if isinstance(s, dict)]
    else:
        return None
    if not raw_list:
        return None
    chart_specs = []
    for s in raw_list:
        if "seriesIds" not in s or not isinstance(s.get("seriesIds"), list) or not s["seriesIds"]:
            continue
        if not isinstance(s.get("seriesNames"), dict):
            s = {**s, "seriesNames": {sid: sid for sid in s["seriesIds"]}}
        chart_specs.append(s)
    return chart_specs if chart_specs else None


def _parse_submit_reply_args(arguments_str: str) -> Tuple[str, Optional[List[Dict[str, Any]]], Optional[List[str]]]:
    """Parse submit_reply tool arguments into (reply, chart_specs, suggested_follow_ups)."""
    try:
        args = json.loads(arguments_str) if isinstance(arguments_str, str) else arguments_str
    except json.JSONDecodeError:
        return ("Invalid submit_reply arguments.", None, None)
    reply = (args.get("reply") or "").strip() or "No reply."
    chart_specs = None
    raw = args.get("chartSpec")
    if raw is not None and isinstance(raw, str) and raw.strip():
        try:
            parsed_spec = json.loads(raw)
            chart_specs = _normalize_chart_specs(parsed_spec)
        except json.JSONDecodeError:
            pass
    elif isinstance(raw, (dict, list)):
        chart_specs = _normalize_chart_specs(raw)
    suggested = args.get("suggestedFollowUps")
    if isinstance(suggested, list) and suggested:
        suggested = [str(s).strip() for s in suggested[:5] if s]
    else:
        suggested = None
    return (reply, chart_specs, suggested)


def _parse_llm_json(content: str) -> Tuple[str, Optional[List[Dict[str, Any]]], Optional[List[str]]]:
    """Parse LLM response content into (reply, chart_specs, suggested_follow_ups)."""
    parsed = _extract_json_from_content(content)
    if not parsed:
        logger.warning("Chart agent LLM response was not valid JSON, using as plain reply: {}", content[:200])
        return (content, None, None)

    reply = parsed.get("reply") or content
    raw_spec = parsed.get("chartSpec")
    chart_specs = _normalize_chart_specs(raw_spec)
    suggested = parsed.get("suggestedFollowUps")
    if isinstance(suggested, list) and suggested:
        suggested = [str(s).strip() for s in suggested[:5] if s]
    else:
        suggested = None
    return (reply, chart_specs, suggested)


def chat(
    message: str,
    *,
    history: Optional[List[Dict[str, str]]] = None,
    api_key: str = "",
    model: str = "gpt-4o-mini",
    base_url: Optional[str] = None,
    timeout: float = 60.0,
) -> Tuple[str, Optional[List[Dict[str, Any]]], Optional[List[str]]]:
    """
    Send user message to the LLM with optional conversation history; return (reply, chart_specs, suggested_follow_ups).

    suggested_follow_ups is an optional list of 2-3 short follow-up questions from the LLM (Phase 4).
    """
    from openai import OpenAI

    history = history or []
    system_content = _system_prompt_with_date()
    system_content = _append_rag_context(system_content, message, api_key, base_url)
    messages: List[Dict[str, str]] = [{"role": "system", "content": system_content}]
    for h in history:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": (h["content"] or "").strip()})
    messages.append({"role": "user", "content": message})

    client = OpenAI(api_key=api_key, base_url=base_url or None)
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.2,
        max_tokens=2048,
        timeout=timeout,
    )
    usage = getattr(response, "usage", None)
    if usage is not None:
        logger.info(
            "LLM token usage: prompt={} completion={} total={}",
            getattr(usage, "prompt_tokens", 0),
            getattr(usage, "completion_tokens", 0),
            getattr(usage, "total_tokens", 0),
        )
    response_model = getattr(response, "model", None)
    if not _response_model_matches_requested(response_model, model):
        raise ModelMismatchError(
            f"Requested model {model!r} but API returned {response_model!r}. Refusing to use a different model."
        )
    choice = response.choices[0] if response.choices else None
    if not choice or not choice.message or not choice.message.content:
        return ("I didn't get a valid response. Please try again.", None, None)

    return _parse_llm_json(choice.message.content.strip())


MAX_TOOL_ROUNDS = 4  # Allow multi-step: e.g. round 1 = 2 tools, round 2 = reply + chartSpec


def chat_with_tools(
    message: str,
    *,
    history: Optional[List[Dict[str, str]]] = None,
    api_key: str = "",
    model: str = "gpt-4o-mini",
    base_url: Optional[str] = None,
    timeout: float = 60.0,
    config: Any = None,
    user: Optional[Any] = None,
    db: Any = None,
    execute_tool_fn: Optional[Any] = None,
    get_tools_fn: Optional[Any] = None,
) -> Tuple[str, Optional[List[Dict[str, Any]]], Optional[List[str]]]:
    """
    Chat with optional tool use. Returns (reply, chart_specs, suggested_follow_ups).
    """
    from openai import OpenAI

    get_tools_fn = get_tools_fn or (lambda: [])
    execute_tool_fn = execute_tool_fn or (lambda *a, **k: "No executor")
    tools = get_tools_fn() if callable(get_tools_fn) else get_tools_fn
    if not tools or not config:
        return chat(
            message,
            history=history,
            api_key=api_key,
            model=model,
            base_url=base_url,
            timeout=timeout,
        )

    history = history or []
    system_content = _system_prompt_with_tools()
    system_content = _append_rag_context(system_content, message, api_key, base_url)
    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_content}]
    for h in history:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": (h["content"] or "").strip()})
    messages.append({"role": "user", "content": message})

    client = OpenAI(api_key=api_key, base_url=base_url or None)
    round_count = 0
    while round_count < MAX_TOOL_ROUNDS:
        round_count += 1
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=0.2,
            max_tokens=2048,
            timeout=timeout,
        )
        usage = getattr(response, "usage", None)
        if usage is not None:
            logger.info(
                "LLM token usage: prompt={} completion={} total={}",
                getattr(usage, "prompt_tokens", 0),
                getattr(usage, "completion_tokens", 0),
                getattr(usage, "total_tokens", 0),
            )
        response_model = getattr(response, "model", None)
        if not _response_model_matches_requested(response_model, model):
            raise ModelMismatchError(
                f"Requested model {model!r} but API returned {response_model!r}."
            )
        choice = response.choices[0] if response.choices else None
        if not choice or not choice.message:
            return ("I didn't get a valid response. Please try again.", None, None)

        msg = choice.message
        tool_calls = getattr(msg, "tool_calls", None) or []

        if not tool_calls:
            content = (msg.content or "").strip()
            if not content:
                return ("I didn't get a valid response. Please try again.", None, None)
            return _parse_llm_json(content)

        # If the model called submit_reply, use it as the final answer (structured output)
        for tc in tool_calls:
            if getattr(tc.function, "name", None) == "submit_reply":
                reply, chart_specs, suggested = _parse_submit_reply_args(
                    tc.function.arguments or "{}"
                )
                return (reply, chart_specs, suggested)

        # Append assistant message with tool_calls
        assistant_msg: Dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
        assistant_msg["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"},
            }
            for tc in tool_calls
        ]
        messages.append(assistant_msg)

        # Execute each tool and append tool results
        for tc in tool_calls:
            name = tc.function.name
            try:
                args_str = tc.function.arguments or "{}"
                args = json.loads(args_str) if isinstance(args_str, str) else args_str
            except json.JSONDecodeError:
                args = {}
            result = execute_tool_fn(name, args, config, user, db)
            if not isinstance(result, str):
                result = str(result)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result[:8000]})

        # Last round used and model still didn't call submit_reply: force one more turn with submit_reply only
        if round_count >= MAX_TOOL_ROUNDS:
            messages.append({
                "role": "user",
                "content": "You have used the maximum tool rounds. You must call submit_reply now with your best answer and any chartSpec (include every series the user asked to plot). Do not call any other tools.",
            })
            try:
                force_response = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    tools=tools,
                    tool_choice={"type": "function", "function": {"name": "submit_reply"}},
                    temperature=0.2,
                    max_tokens=2048,
                    timeout=timeout,
                )
                force_choice = force_response.choices[0] if force_response.choices else None
                if force_choice and force_choice.message and getattr(force_choice.message, "tool_calls", None):
                    for tc in force_choice.message.tool_calls:
                        if getattr(tc.function, "name", None) == "submit_reply":
                            return _parse_submit_reply_args(tc.function.arguments or "{}")
            except Exception as e:
                logger.warning("Forced submit_reply round failed: {}", e)
            return ("I reached the maximum number of tool rounds. Please try a shorter question.", None, None)

    return ("I reached the maximum number of tool rounds. Please try a shorter question.", None, None)

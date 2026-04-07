"""Phase 2: RAG pipeline for the Macro Assistant.

Embeds curated knowledge chunks (OpenAI), stores in memory, retrieves by cosine similarity,
and returns formatted context to inject into the system prompt.
"""

from __future__ import annotations

import threading
from typing import Any, List, Optional, Tuple

from loguru import logger

_index: Optional[List[Tuple[List[float], str, str]]] = None
_index_chunk_count: int = 0
_index_lock = threading.Lock()
_embedding_model = "text-embedding-3-small"

_client_cache: dict = {}


def _get_client(api_key: str, base_url: Optional[str] = None) -> Any:
    """Reuse an OpenAI client for the same (api_key, base_url) pair."""
    cache_key = (api_key, base_url)
    if cache_key not in _client_cache:
        from openai import OpenAI
        _client_cache[cache_key] = OpenAI(api_key=api_key, base_url=base_url or None)
    return _client_cache[cache_key]


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _embed(text: str, client: Any) -> List[float]:
    resp = client.embeddings.create(model=_embedding_model, input=text.strip()[:8000])
    return resp.data[0].embedding


def _ensure_index(api_key: str, base_url: Optional[str] = None) -> bool:
    """Build in-memory index from knowledge chunks if not already built. Thread-safe with invalidation."""
    global _index, _index_chunk_count
    from macro_mechanics.chart_agent.knowledge_base import get_all_chunks
    chunks = get_all_chunks()
    current_count = len(chunks)

    if _index is not None and _index_chunk_count == current_count:
        return True

    with _index_lock:
        if _index is not None and _index_chunk_count == current_count:
            return True
        try:
            client = _get_client(api_key, base_url)
            if not chunks:
                return False
            texts = [f"{title}\n{text}"[:8000] for title, text in chunks]
            resp = client.embeddings.create(model=_embedding_model, input=texts)
            embeddings = [d.embedding for d in resp.data]
            _index = [(emb, title, text) for emb, (title, text) in zip(embeddings, chunks)]
            _index_chunk_count = current_count
            logger.info("RAG index built with {} chunks", len(_index))
            return True
        except Exception as e:
            logger.warning("RAG index build failed: {}", e)
            return False


def retrieve(
    query: str,
    api_key: str,
    base_url: Optional[str] = None,
    top_k: int = 4,
) -> List[Tuple[str, str]]:
    """
    Retrieve top-k most relevant (title, text) chunks for the query.
    Returns list of (title, text). Builds index on first call (requires API key).
    """
    if not api_key or not query.strip():
        return []
    if not _ensure_index(api_key, base_url) or _index is None:
        return []
    try:
        client = _get_client(api_key, base_url)
        q_emb = _embed(query.strip()[:2000], client)
        scored = [(_cosine_similarity(q_emb, emb), title, text) for emb, title, text in _index]
        scored.sort(key=lambda x: -x[0])
        return [(title, text) for _, title, text in scored[:top_k]]
    except Exception as e:
        logger.warning("RAG retrieve failed: {}", e)
        return []


def get_context_for_prompt(
    user_message: str,
    api_key: str,
    base_url: Optional[str] = None,
    top_k: int = 4,
    max_chars: int = 2500,
) -> str:
    """
    Retrieve relevant chunks and format as a string to inject into the system prompt.
    Returns empty string if no key or no results. Truncates to max_chars total.
    """
    chunks = retrieve(user_message, api_key, base_url, top_k=top_k)
    if not chunks:
        return ""
    parts = []
    total = 0
    for title, text in chunks:
        block = f"[{title}]\n{text}"
        if total + len(block) > max_chars:
            remaining = max_chars - total - 20
            if remaining > 0:
                parts.append(block[:remaining] + "...")
            break
        parts.append(block)
        total += len(block)
    if not parts:
        return ""
    return "Relevant context (use to ground your answer; cite when appropriate):\n" + "\n\n".join(parts)

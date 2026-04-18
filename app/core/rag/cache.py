import hashlib
import logging
import time
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# In-memory cache with TTL
_cache: Dict[str, Dict[str, Any]] = {}
DEFAULT_TTL = 300  # 5 minutes


def _make_key(query: str, chat_type: str) -> str:
    """Create a cache key from query and chat type."""
    raw = f"{chat_type}:{query.strip().lower()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def get_cached_context(query: str, chat_type: str) -> Optional[str]:
    """
    Look up a cached RAG context for a query.

    Returns the cached context_text if found and not expired, else None.
    """
    key = _make_key(query, chat_type)
    entry = _cache.get(key)
    if entry is None:
        return None

    if time.time() - entry["timestamp"] > entry.get("ttl", DEFAULT_TTL):
        del _cache[key]
        return None

    logger.info(f"[RAG CACHE] Hit for key {key[:8]}...")
    return entry["context_text"]


def set_cached_context(
    query: str,
    chat_type: str,
    context_text: str,
    ttl: int = DEFAULT_TTL,
) -> None:
    """Store a RAG context in the cache."""
    key = _make_key(query, chat_type)
    _cache[key] = {
        "context_text": context_text,
        "timestamp": time.time(),
        "ttl": ttl,
    }
    logger.info(f"[RAG CACHE] Stored key {key[:8]}... (TTL={ttl}s)")


def clear_cache() -> int:
    """Clear all cached entries. Returns the number of entries cleared."""
    count = len(_cache)
    _cache.clear()
    logger.info(f"[RAG CACHE] Cleared {count} entries")
    return count


def cleanup_expired() -> int:
    """Remove expired entries. Returns the number of entries removed."""
    now = time.time()
    expired_keys = [
        k for k, v in _cache.items()
        if now - v["timestamp"] > v.get("ttl", DEFAULT_TTL)
    ]
    for k in expired_keys:
        del _cache[k]
    if expired_keys:
        logger.info(f"[RAG CACHE] Cleaned up {len(expired_keys)} expired entries")
    return len(expired_keys)

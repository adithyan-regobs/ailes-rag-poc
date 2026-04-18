import logging
from typing import List, Optional
from app.config.settings import settings
from app.core.rag.models import FusedResult, RankedResult

logger = logging.getLogger(__name__)

# Singleton for cross-encoder model
_reranker_model = None


def _get_reranker_model():
    """Lazy-load the cross-encoder reranker model (singleton)."""
    global _reranker_model
    if _reranker_model is None:
        from sentence_transformers import CrossEncoder

        _reranker_model = CrossEncoder(settings.RERANKER_MODEL_NAME)
        logger.info(f"[RERANKER] Loaded model: {settings.RERANKER_MODEL_NAME}")
    return _reranker_model


def rerank(
    query: str,
    candidates: List[FusedResult],
    top_k: Optional[int] = None,
) -> List[RankedResult]:
    """
    Re-rank candidates using a cross-encoder model.

    Scores each (query, passage) pair and returns the top results.

    Args:
        query: The original user query.
        candidates: Fused results from RRF to re-rank.
        top_k: Number of top results to return (defaults to settings.RAG_TOP_K_RERANK).

    Returns:
        List of RankedResult sorted by reranker score descending.
    """
    if top_k is None:
        top_k = settings.RAG_TOP_K_RERANK

    if not candidates:
        return []

    try:
        model = _get_reranker_model()

        # Prepare (query, passage) pairs
        pairs = [(query, candidate.text) for candidate in candidates]

        # Score all pairs
        scores = model.predict(pairs)

        # Combine scores with candidates
        ranked = []
        for candidate, score in zip(candidates, scores):
            ranked.append(
                RankedResult(
                    id=candidate.id,
                    text=candidate.text,
                    rerank_score=float(score),
                    rrf_score=candidate.rrf_score,
                    metadata=candidate.metadata,
                )
            )

        # Sort by reranker score descending and take top_k
        ranked.sort(key=lambda x: x.rerank_score, reverse=True)
        ranked = ranked[:top_k]

        logger.info(
            f"[RERANKER] Reranked {len(candidates)} candidates → top {len(ranked)}"
        )
        return ranked

    except Exception as e:
        logger.error(f"[RERANKER] Reranking failed: {e}")
        # Fallback: return candidates sorted by RRF score
        fallback = [
            RankedResult(
                id=c.id,
                text=c.text,
                rerank_score=c.rrf_score,
                rrf_score=c.rrf_score,
                metadata=c.metadata,
            )
            for c in candidates[:top_k]
        ]
        return fallback

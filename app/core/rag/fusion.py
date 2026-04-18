import logging
from typing import Dict, List
from app.config.settings import settings
from app.core.rag.models import RetrievedChunk, FusedResult

logger = logging.getLogger(__name__)


def reciprocal_rank_fusion(
    result_lists: List[List[RetrievedChunk]],
    k: int = None,
) -> List[FusedResult]:
    """
    Merge multiple ranked result lists using Reciprocal Rank Fusion (RRF).

    RRF_score(doc) = sum(1 / (k + rank_i(doc))) for each list i

    Args:
        result_lists: Multiple lists of RetrievedChunk, each sorted by score descending.
        k: RRF constant (defaults to settings.RAG_RRF_K, typically 60).

    Returns:
        Deduplicated, merged list sorted by RRF score descending.
    """
    if k is None:
        k = settings.RAG_RRF_K

    # Accumulate RRF scores and track best metadata per chunk
    rrf_scores: Dict[str, float] = {}
    dense_scores: Dict[str, float] = {}
    sparse_scores: Dict[str, float] = {}
    chunk_data: Dict[str, RetrievedChunk] = {}

    for result_list in result_lists:
        for rank, chunk in enumerate(result_list, start=1):
            rrf_score = 1.0 / (k + rank)
            rrf_scores[chunk.id] = rrf_scores.get(chunk.id, 0.0) + rrf_score

            # Track per-source scores
            if chunk.source == "dense":
                dense_scores[chunk.id] = max(
                    dense_scores.get(chunk.id, 0.0), chunk.score
                )
            elif chunk.source == "sparse":
                sparse_scores[chunk.id] = max(
                    sparse_scores.get(chunk.id, 0.0), chunk.score
                )

            # Keep the chunk data (prefer the one with higher original score)
            if chunk.id not in chunk_data or chunk.score > chunk_data[chunk.id].score:
                chunk_data[chunk.id] = chunk

    # Build fused results
    fused = []
    for chunk_id, rrf_score in rrf_scores.items():
        chunk = chunk_data[chunk_id]
        fused.append(
            FusedResult(
                id=chunk_id,
                text=chunk.text,
                rrf_score=rrf_score,
                dense_score=dense_scores.get(chunk_id),
                sparse_score=sparse_scores.get(chunk_id),
                metadata=chunk.metadata,
            )
        )

    # Sort by RRF score descending
    fused.sort(key=lambda x: x.rrf_score, reverse=True)

    logger.info(
        f"[RRF FUSION] Merged {sum(len(rl) for rl in result_lists)} results "
        f"from {len(result_lists)} lists → {len(fused)} unique chunks"
    )
    return fused

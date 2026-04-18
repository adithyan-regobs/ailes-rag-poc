import logging
from typing import List, Optional
from qdrant_client import QdrantClient
from qdrant_client.models import ScoredPoint
from app.config.settings import settings
from app.core.rag.models import RetrievedChunk

logger = logging.getLogger(__name__)

# Singleton instances for expensive resources
_qdrant_client: Optional[QdrantClient] = None
_embedding_model = None


def _get_qdrant_client() -> QdrantClient:
    """Get or create singleton Qdrant client."""
    global _qdrant_client
    if _qdrant_client is None:
        kwargs = {"url": settings.QDRANT_URL, "timeout": 30}
        if settings.QDRANT_API_KEY:
            kwargs["api_key"] = settings.QDRANT_API_KEY
        _qdrant_client = QdrantClient(**kwargs)
        logger.info(f"[DENSE RETRIEVAL] Connected to Qdrant at {settings.QDRANT_URL}")
    return _qdrant_client


def _get_embedding_model():
    """Lazy-load the BGE embedding model (singleton)."""
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer

        _embedding_model = SentenceTransformer(settings.BGE_MODEL_NAME)
        logger.info(f"[DENSE RETRIEVAL] Loaded embedding model: {settings.BGE_MODEL_NAME}")
    return _embedding_model


def embed_query(query: str) -> List[float]:
    """Generate a dense embedding for a query using BGE model."""
    model = _get_embedding_model()
    # BGE models recommend prepending "Represent this sentence for searching relevant passages:"
    prefixed = f"Represent this sentence for searching relevant passages: {query}"
    embedding = model.encode(prefixed, normalize_embeddings=True)
    return embedding.tolist()


async def dense_search(
    query: str,
    top_k: Optional[int] = None,
    score_threshold: Optional[float] = None,
) -> List[RetrievedChunk]:
    """
    Search Qdrant using dense (BGE) embeddings.

    Args:
        query: The search query text.
        top_k: Number of results to return (defaults to settings.RAG_TOP_K_RETRIEVAL).
        score_threshold: Minimum similarity score to include.

    Returns:
        List of RetrievedChunk with scores and metadata.
    """
    if top_k is None:
        top_k = settings.RAG_TOP_K_RETRIEVAL

    try:
        # Generate query embedding
        query_vector = embed_query(query)

        # Search Qdrant
        client = _get_qdrant_client()
        results: List[ScoredPoint] = client.search(
            collection_name=settings.QDRANT_COLLECTION_NAME,
            query_vector=("dense", query_vector),
            limit=top_k,
            score_threshold=score_threshold,
            with_payload=True,
        )

        chunks = []
        for point in results:
            payload = point.payload or {}
            chunks.append(
                RetrievedChunk(
                    id=str(point.id),
                    text=payload.get("text", ""),
                    score=point.score,
                    source="dense",
                    metadata={
                        k: v for k, v in payload.items() if k != "text"
                    },
                )
            )

        logger.info(f"[DENSE RETRIEVAL] Query: '{query[:50]}...' → {len(chunks)} results")
        return chunks

    except Exception as e:
        logger.error(f"[DENSE RETRIEVAL] Search failed: {e}")
        return []

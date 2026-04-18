import logging
import pickle
from typing import Dict, List, Optional, Tuple
from qdrant_client.models import SparseVector
from app.config.settings import settings
from app.core.rag.models import RetrievedChunk
from app.core.rag.dense_retrieval import _get_qdrant_client

logger = logging.getLogger(__name__)

# Singleton for BM25 vocabulary mapping
_bm25_vocab: Optional[Dict] = None


def _load_bm25_vocab() -> Dict:
    """Load the BM25 word-to-index mapping from the .pkl file."""
    global _bm25_vocab
    if _bm25_vocab is None:
        try:
            with open(settings.BM25_PKL_PATH, "rb") as f:
                _bm25_vocab = pickle.load(f)
            logger.info(
                f"[SPARSE RETRIEVAL] Loaded BM25 vocab from {settings.BM25_PKL_PATH} "
                f"({len(_bm25_vocab)} terms)"
            )
        except FileNotFoundError:
            logger.error(
                f"[SPARSE RETRIEVAL] BM25 vocab file not found: {settings.BM25_PKL_PATH}"
            )
            _bm25_vocab = {}
        except Exception as e:
            logger.error(f"[SPARSE RETRIEVAL] Failed to load BM25 vocab: {e}")
            _bm25_vocab = {}
    return _bm25_vocab


def _tokenize(text: str) -> List[str]:
    """Simple whitespace + lowercasing tokenizer."""
    import re

    text = text.lower()
    # Keep alphanumeric and basic punctuation relevant to legal text
    tokens = re.findall(r"\b[a-z0-9]+(?:'[a-z]+)?\b", text)
    return tokens


def query_to_sparse_vector(query: str) -> Tuple[List[int], List[float]]:
    """
    Convert a query string into a sparse BM25 vector using the .pkl vocab mapping.

    Returns:
        Tuple of (indices, values) for the sparse vector.
    """
    vocab = _load_bm25_vocab()
    if not vocab:
        return [], []

    tokens = _tokenize(query)

    # Count term frequencies in the query
    tf: Dict[int, int] = {}
    for token in tokens:
        idx = vocab.get(token)
        if idx is not None:
            tf[idx] = tf.get(idx, 0) + 1

    if not tf:
        return [], []

    indices = sorted(tf.keys())
    values = [float(tf[idx]) for idx in indices]

    return indices, values


async def sparse_search(
    query: str,
    top_k: Optional[int] = None,
    score_threshold: Optional[float] = None,
) -> List[RetrievedChunk]:
    """
    Search Qdrant using sparse (BM25) vectors.

    Args:
        query: The search query text.
        top_k: Number of results to return.
        score_threshold: Minimum score threshold.

    Returns:
        List of RetrievedChunk with scores and metadata.
    """
    if top_k is None:
        top_k = settings.RAG_TOP_K_RETRIEVAL

    try:
        indices, values = query_to_sparse_vector(query)

        if not indices:
            logger.warning(
                f"[SPARSE RETRIEVAL] No vocab matches for query: '{query[:50]}...'"
            )
            return []

        sparse_vector = SparseVector(indices=indices, values=values)

        client = _get_qdrant_client()
        results = client.search(
            collection_name=settings.QDRANT_COLLECTION_NAME,
            query_vector=("sparse", sparse_vector),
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
                    source="sparse",
                    metadata={
                        k: v for k, v in payload.items() if k != "text"
                    },
                )
            )

        logger.info(
            f"[SPARSE RETRIEVAL] Query: '{query[:50]}...' → {len(chunks)} results"
        )
        return chunks

    except Exception as e:
        logger.error(f"[SPARSE RETRIEVAL] Search failed: {e}")
        return []

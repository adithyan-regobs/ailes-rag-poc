from pydantic import BaseModel
from typing import List, Optional, Dict, Any


class ExpandedQuery(BaseModel):
    """A single expanded query with its category."""
    text: str
    category: str  # "statute" or "judgment"


class RetrievedChunk(BaseModel):
    """A single retrieved document chunk from Qdrant."""
    id: str
    text: str
    score: float
    source: str  # "dense" or "sparse"
    metadata: Dict[str, Any] = {}


class FusedResult(BaseModel):
    """A result after RRF fusion, combining dense + sparse scores."""
    id: str
    text: str
    rrf_score: float
    dense_score: Optional[float] = None
    sparse_score: Optional[float] = None
    metadata: Dict[str, Any] = {}


class RankedResult(BaseModel):
    """A result after cross-encoder reranking."""
    id: str
    text: str
    rerank_score: float
    rrf_score: float
    metadata: Dict[str, Any] = {}


class RAGContext(BaseModel):
    """The assembled RAG context ready for LLM prompt injection."""
    context_text: str
    sources: List[Dict[str, Any]] = []
    total_chunks_retrieved: int = 0
    total_chunks_after_fusion: int = 0
    total_chunks_after_rerank: int = 0
    query_expansions: List[ExpandedQuery] = []


class RAGResult(BaseModel):
    """Full result from the RAG pipeline."""
    rag_needed: bool
    context: Optional[RAGContext] = None
    error: Optional[str] = None
    latency_ms: Optional[float] = None

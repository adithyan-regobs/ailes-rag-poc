import logging
from typing import List
from app.core.rag.models import RankedResult, RAGContext, ExpandedQuery

logger = logging.getLogger(__name__)

# Approximate token limit for RAG context (leave room for system prompt + history)
MAX_CONTEXT_TOKENS = 2000
# Rough estimate: 1 token ≈ 4 characters
CHARS_PER_TOKEN = 4


def assemble_context(
    ranked_results: List[RankedResult],
    query_expansions: List[ExpandedQuery],
    total_retrieved: int = 0,
    total_fused: int = 0,
) -> RAGContext:
    """
    Assemble the final RAG context from ranked results.

    Formats results into a structured text block for LLM prompt injection,
    respecting token limits.

    Args:
        ranked_results: The final reranked + boosted results.
        query_expansions: The expanded queries used (for metadata).
        total_retrieved: Total chunks retrieved before fusion.
        total_fused: Total chunks after fusion.

    Returns:
        RAGContext with formatted text and source metadata.
    """
    if not ranked_results:
        return RAGContext(
            context_text="",
            sources=[],
            total_chunks_retrieved=total_retrieved,
            total_chunks_after_fusion=total_fused,
            total_chunks_after_rerank=0,
            query_expansions=query_expansions,
        )

    max_chars = MAX_CONTEXT_TOKENS * CHARS_PER_TOKEN
    sections = []
    sources = []
    current_chars = 0

    # Header
    header = "=== RELEVANT LEGAL CONTEXT ===\n"
    current_chars += len(header)

    for i, result in enumerate(ranked_results):
        # Determine document type label from metadata
        doc_type = result.metadata.get("type", "").upper()
        if not doc_type:
            doc_type = _infer_type(result.text)

        title = result.metadata.get("title", "")
        citation = result.metadata.get("citation", "")
        court = result.metadata.get("court", "")

        # Build the section
        label_parts = [f"[{doc_type}]"] if doc_type else []
        if title:
            label_parts.append(title)
        if citation:
            label_parts.append(f"({citation})")
        if court:
            label_parts.append(f"— {court}")

        label = " ".join(label_parts)
        text = result.text.strip()

        section = f"\n{label}\n{text}\n"

        # Check token budget
        if current_chars + len(section) > max_chars:
            # Try to fit a truncated version
            remaining = max_chars - current_chars - len(label) - 20
            if remaining > 200:
                truncated_text = text[:remaining] + "..."
                section = f"\n{label}\n{truncated_text}\n"
                sections.append(section)
                sources.append(_build_source_entry(result, i + 1))
            break

        sections.append(section)
        sources.append(_build_source_entry(result, i + 1))
        current_chars += len(section)

    context_text = header + "".join(sections) if sections else ""

    logger.info(
        f"[CONTEXT ASSEMBLY] Assembled {len(sections)} chunks, "
        f"~{current_chars // CHARS_PER_TOKEN} tokens"
    )

    return RAGContext(
        context_text=context_text,
        sources=sources,
        total_chunks_retrieved=total_retrieved,
        total_chunks_after_fusion=total_fused,
        total_chunks_after_rerank=len(ranked_results),
        query_expansions=query_expansions,
    )


def _infer_type(text: str) -> str:
    """Infer document type from content if metadata is missing."""
    text_lower = text.lower()[:500]
    if any(kw in text_lower for kw in ["section", "act", "subsection", "regulation"]):
        return "STATUTE"
    if any(kw in text_lower for kw in ["v ", "judgment", "appeal", "court"]):
        return "CASE LAW"
    return "LEGAL EXCERPT"


def _build_source_entry(result: RankedResult, rank: int) -> dict:
    """Build a source metadata dict for tracking."""
    return {
        "rank": rank,
        "id": result.id,
        "title": result.metadata.get("title", ""),
        "type": result.metadata.get("type", ""),
        "citation": result.metadata.get("citation", ""),
        "court": result.metadata.get("court", ""),
        "rerank_score": round(result.rerank_score, 4),
        "rrf_score": round(result.rrf_score, 4),
    }

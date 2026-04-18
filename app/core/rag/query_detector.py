import logging
from typing import List, Optional
from app.core.chat.vertex_ai import VertexAIService

logger = logging.getLogger(__name__)

# Queries that clearly don't need RAG
NON_RAG_PATTERNS = [
    "hello", "hi", "hey", "good morning", "good evening",
    "thank you", "thanks", "bye", "goodbye",
    "how are you", "what is your name", "who are you",
    "yes", "no", "ok", "okay", "sure", "fine",
]

# Queries that strongly suggest RAG is needed
RAG_KEYWORDS = [
    "law", "legal", "statute", "section", "act",
    "court", "judge", "judgment", "ruling", "precedent",
    "case law", "divorce", "custody", "maintenance",
    "financial order", "ancillary relief", "form e",
    "matrimonial", "family law", "child arrangement",
    "pension", "asset", "property", "settlement",
    "rights", "obligations", "entitled", "claim",
    "what does the law say", "according to law",
    "is it legal", "legally", "legislation",
]


async def detect_rag_need(
    query: str,
    chat_history: Optional[List[dict]] = None,
    chat_type: str = "general",
    vertex_service: Optional[VertexAIService] = None,
) -> bool:
    """
    Determine whether a user query requires RAG (legal knowledge retrieval).

    Uses a two-stage approach:
    1. Fast keyword check — catches obvious cases without an LLM call.
    2. LLM-based classification — for ambiguous queries, asks Llama to decide.
    """
    query_lower = query.lower().strip()

    # Stage 1: Quick keyword-based detection
    # Skip RAG for trivial messages
    if query_lower in NON_RAG_PATTERNS or len(query_lower) < 5:
        logger.info(f"[RAG DETECTOR] Skipping RAG — trivial query: {query_lower[:50]}")
        return False

    # Trigger RAG for obvious legal queries
    for keyword in RAG_KEYWORDS:
        if keyword in query_lower:
            logger.info(f"[RAG DETECTOR] RAG needed — keyword match: '{keyword}'")
            return True

    # Case chat always gets RAG (legal context is always relevant)
    if chat_type == "case":
        logger.info("[RAG DETECTOR] RAG needed — case chat type")
        return True

    # Stage 2: LLM-based classification for ambiguous queries
    if vertex_service is None:
        vertex_service = VertexAIService()

    try:
        detection_prompt = (
            "You are a classifier. Determine if the following user query requires "
            "retrieval of legal knowledge (statutes, case law, legal precedents) to "
            "answer properly.\n\n"
            f"User query: \"{query}\"\n\n"
            "Respond with ONLY 'YES' or 'NO'. Nothing else."
        )

        response = await vertex_service.get_chat_response(
            query=detection_prompt,
            user_id="system-rag-detector",
            max_tokens=10,
            temperature=0.1,
        )

        answer = response.get("response", "").strip().upper()
        needs_rag = "YES" in answer
        logger.info(f"[RAG DETECTOR] LLM classification: {answer} → needs_rag={needs_rag}")
        return needs_rag

    except Exception as e:
        logger.error(f"[RAG DETECTOR] LLM classification failed: {e}, defaulting to True")
        return True

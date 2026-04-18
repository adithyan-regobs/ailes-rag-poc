import json
import logging
from typing import List, Optional
from app.core.chat.vertex_ai import VertexAIService
from app.core.rag.models import ExpandedQuery

logger = logging.getLogger(__name__)

EXPANSION_PROMPT = """You are a legal search query expansion system. Given a user's legal question, generate search queries to find relevant UK legal material.

Generate TWO categories of queries:

1. STATUTE queries (3-5): Focused on finding relevant legislation, acts, and statutory provisions.
2. JUDGMENT queries (3-5): Focused on finding relevant case law, court judgments, and legal precedents.

User question: "{query}"

Respond in this exact JSON format only, no other text:
{{"statute_queries": ["query1", "query2", "query3"], "judgment_queries": ["query1", "query2", "query3"]}}"""


async def expand_query(
    query: str,
    chat_context: Optional[str] = None,
    vertex_service: Optional[VertexAIService] = None,
) -> List[ExpandedQuery]:
    """
    Expand a user query into multiple statute-focused and judgment-focused
    search queries using the Llama model via Vertex AI.
    """
    if vertex_service is None:
        vertex_service = VertexAIService()

    prompt = EXPANSION_PROMPT.format(query=query)
    if chat_context:
        prompt += f"\n\nAdditional conversation context:\n{chat_context}"

    try:
        response = await vertex_service.get_chat_response(
            query=prompt,
            user_id="system-query-expander",
            max_tokens=512,
            temperature=0.3,
        )

        raw_text = response.get("response", "").strip()
        expanded = _parse_expansion_response(raw_text)

        if not expanded:
            # Fallback: use original query as both categories
            logger.warning("[QUERY EXPANDER] Failed to parse LLM response, using fallback")
            expanded = [
                ExpandedQuery(text=query, category="statute"),
                ExpandedQuery(text=query, category="judgment"),
            ]

        logger.info(f"[QUERY EXPANDER] Generated {len(expanded)} expanded queries")
        return expanded

    except Exception as e:
        logger.error(f"[QUERY EXPANDER] Expansion failed: {e}, using original query")
        return [
            ExpandedQuery(text=query, category="statute"),
            ExpandedQuery(text=query, category="judgment"),
        ]


def _parse_expansion_response(raw_text: str) -> List[ExpandedQuery]:
    """Parse the LLM's JSON response into ExpandedQuery objects."""
    try:
        # Try to extract JSON from the response
        # The LLM might include extra text around the JSON
        start = raw_text.find("{")
        end = raw_text.rfind("}") + 1
        if start == -1 or end == 0:
            return []

        json_str = raw_text[start:end]
        data = json.loads(json_str)

        expanded = []
        for q in data.get("statute_queries", []):
            if isinstance(q, str) and q.strip():
                expanded.append(ExpandedQuery(text=q.strip(), category="statute"))

        for q in data.get("judgment_queries", []):
            if isinstance(q, str) and q.strip():
                expanded.append(ExpandedQuery(text=q.strip(), category="judgment"))

        return expanded

    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.warning(f"[QUERY EXPANDER] JSON parse error: {e}")
        return []

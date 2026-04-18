import logging
from typing import List
from app.core.rag.models import RankedResult

logger = logging.getLogger(__name__)

# Courts relevant to family law (higher boost)
FAMILY_COURTS = [
    "family court",
    "family division",
    "high court family",
    "court of appeal family",
    "supreme court",
]

# Key family law statutes (boost when referenced)
KEY_STATUTES = [
    "matrimonial causes act",
    "children act",
    "family law act",
    "child support act",
    "domestic abuse act",
    "matrimonial and family proceedings act",
    "family procedure rules",
    "civil partnership act",
    "marriage act",
    "inheritance act",
    "trusts of land",
]

# Boost weights
COURT_BOOST = 0.05
STATUTE_BOOST = 0.08
JURISDICTION_BOOST = 0.03


def apply_metadata_boosts(
    results: List[RankedResult],
) -> List[RankedResult]:
    """
    Apply metadata-based score boosts to reranked results.

    Boosts results that come from:
    - Relevant family courts
    - Key family law statutes
    - UK jurisdiction

    The boosts are additive to the rerank_score.
    """
    if not results:
        return results

    for result in results:
        boost = 0.0
        text_lower = result.text.lower()
        metadata = result.metadata

        # Court relevance boost
        court = metadata.get("court", "").lower()
        if any(fc in court for fc in FAMILY_COURTS):
            boost += COURT_BOOST
        elif any(fc in text_lower for fc in FAMILY_COURTS):
            boost += COURT_BOOST * 0.5

        # Statute relevance boost
        doc_type = metadata.get("type", "").lower()
        title = metadata.get("title", "").lower()
        if doc_type in ("statute", "legislation", "act"):
            if any(s in title for s in KEY_STATUTES):
                boost += STATUTE_BOOST
        # Also check text content for statute references
        for statute in KEY_STATUTES:
            if statute in text_lower:
                boost += STATUTE_BOOST * 0.3
                break

        # UK jurisdiction boost
        jurisdiction = metadata.get("jurisdiction", "").lower()
        if "uk" in jurisdiction or "england" in jurisdiction or "wales" in jurisdiction:
            boost += JURISDICTION_BOOST

        if boost > 0:
            result.rerank_score += boost

    # Re-sort after boosting
    results.sort(key=lambda x: x.rerank_score, reverse=True)

    boosted_count = sum(1 for r in results if r.rerank_score > 0)
    logger.info(f"[METADATA FILTER] Applied boosts to {boosted_count} results")
    return results

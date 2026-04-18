import asyncio
import logging
import time
from typing import List, Optional
from app.config.settings import settings
from app.core.chat.vertex_ai import VertexAIService
from app.core.rag.models import RAGResult, RetrievedChunk, ExpandedQuery
from app.core.rag.query_detector import detect_rag_need
from app.core.rag.query_expander import expand_query
from app.core.rag.dense_retrieval import dense_search
from app.core.rag.sparse_retrieval import sparse_search
from app.core.rag.fusion import reciprocal_rank_fusion
from app.core.rag.reranker import rerank
from app.core.rag.metadata_filter import apply_metadata_boosts
from app.core.rag.context_assembler import assemble_context

logger = logging.getLogger(__name__)


class RAGPipeline:
    """Orchestrates the full RAG pipeline: detect → expand → retrieve → fuse → rerank → assemble."""

    def __init__(self, vertex_service: Optional[VertexAIService] = None):
        self.vertex_service = vertex_service or VertexAIService()

    async def run(
        self,
        query: str,
        chat_history: Optional[List[dict]] = None,
        chat_type: str = "general",
        skip_detection: bool = False,
    ) -> RAGResult:
        """
        Execute the full RAG pipeline.

        Args:
            query: The user's query.
            chat_history: Recent chat messages for context.
            chat_type: "general", "case", or "report".
            skip_detection: If True, skip RAG detection and always retrieve.

        Returns:
            RAGResult with context and metadata.
        """
        start_time = time.time()

        # Check if RAG is globally enabled
        if not settings.RAG_ENABLED:
            logger.info("[RAG PIPELINE] RAG is disabled via settings")
            return RAGResult(rag_needed=False, latency_ms=0)

        try:
            # Step 1: Detect if RAG is needed
            if not skip_detection:
                rag_needed = await detect_rag_need(
                    query=query,
                    chat_history=chat_history,
                    chat_type=chat_type,
                    vertex_service=self.vertex_service,
                )
                if not rag_needed:
                    latency = (time.time() - start_time) * 1000
                    logger.info(f"[RAG PIPELINE] RAG not needed ({latency:.0f}ms)")
                    return RAGResult(rag_needed=False, latency_ms=latency)

            # Step 2: Query expansion
            chat_context = None
            if chat_history:
                chat_context = "\n".join(
                    f"{m.get('role', 'user')}: {m.get('content', '')}"
                    for m in chat_history[-5:]
                )

            expanded_queries = await expand_query(
                query=query,
                chat_context=chat_context,
                vertex_service=self.vertex_service,
            )

            # Step 3: Parallel retrieval (dense + sparse) for all expanded queries
            all_dense_results, all_sparse_results = await self._parallel_retrieve(
                expanded_queries
            )

            # Step 4: RRF fusion
            all_result_lists = all_dense_results + all_sparse_results
            total_retrieved = sum(len(rl) for rl in all_result_lists)

            if total_retrieved == 0:
                latency = (time.time() - start_time) * 1000
                logger.warning(f"[RAG PIPELINE] No results retrieved ({latency:.0f}ms)")
                return RAGResult(
                    rag_needed=True,
                    context=None,
                    latency_ms=latency,
                )

            fused = reciprocal_rank_fusion(all_result_lists)

            # Step 5: Rerank top candidates
            # Take top 50 from fusion for reranking (balance speed vs quality)
            candidates_for_rerank = fused[:50]
            ranked = rerank(query, candidates_for_rerank)

            # Step 6: Metadata filtering & boosting
            ranked = apply_metadata_boosts(ranked)

            # Step 7: Context assembly
            context = assemble_context(
                ranked_results=ranked,
                query_expansions=expanded_queries,
                total_retrieved=total_retrieved,
                total_fused=len(fused),
            )

            latency = (time.time() - start_time) * 1000
            logger.info(
                f"[RAG PIPELINE] Complete: {total_retrieved} retrieved → "
                f"{len(fused)} fused → {len(ranked)} reranked → "
                f"{len(context.sources)} in context ({latency:.0f}ms)"
            )

            return RAGResult(
                rag_needed=True,
                context=context,
                latency_ms=latency,
            )

        except Exception as e:
            latency = (time.time() - start_time) * 1000
            logger.error(f"[RAG PIPELINE] Pipeline failed: {e} ({latency:.0f}ms)")
            return RAGResult(
                rag_needed=True,
                error=str(e),
                latency_ms=latency,
            )

    async def _parallel_retrieve(
        self,
        expanded_queries: List[ExpandedQuery],
    ) -> tuple:
        """Run dense and sparse retrieval in parallel for all queries."""
        dense_tasks = []
        sparse_tasks = []

        for eq in expanded_queries:
            dense_tasks.append(dense_search(eq.text))
            sparse_tasks.append(sparse_search(eq.text))

        # Run all retrievals concurrently
        all_results = await asyncio.gather(
            *dense_tasks, *sparse_tasks, return_exceptions=True
        )

        n_dense = len(dense_tasks)
        dense_results = []
        sparse_results = []

        for i, result in enumerate(all_results):
            if isinstance(result, Exception):
                logger.error(f"[RAG PIPELINE] Retrieval task {i} failed: {result}")
                continue
            if i < n_dense:
                dense_results.append(result)
            else:
                sparse_results.append(result)

        return dense_results, sparse_results

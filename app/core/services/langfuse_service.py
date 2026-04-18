import asyncio
import logging
import os
from typing import Dict, Any, Optional
from datetime import datetime
from langfuse import get_client
from app.config.settings import settings

logger = logging.getLogger(__name__)


class LangfuseService:
    def __init__(self):
        self.client = None
        self._initialized = False
        
    def _initialize_client(self):
        """Lazy initialization of Langfuse client"""
        if self._initialized:
            return
            
        try:
            if settings.LANGFUSE_SECRET_KEY and settings.LANGFUSE_PUBLIC_KEY:
                # Set environment variables for Langfuse client
                os.environ['LANGFUSE_SECRET_KEY'] = settings.LANGFUSE_SECRET_KEY
                os.environ['LANGFUSE_PUBLIC_KEY'] = settings.LANGFUSE_PUBLIC_KEY
                # Support both LANGFUSE_HOST and LANGFUSE_BASE_URL
                host = settings.LANGFUSE_BASE_URL or settings.LANGFUSE_HOST
                os.environ['LANGFUSE_HOST'] = host
                os.environ['LANGFUSE_BASE_URL'] = host
                
                # Initialize client (reads from environment variables)
                self.client = get_client()
                logger.info("Langfuse client initialized successfully")
            else:
                logger.warning("Langfuse keys not configured, logging disabled")
                self.client = None
        except Exception as e:
            logger.error(f"Failed to initialize Langfuse client: {str(e)}")
            self.client = None
        finally:
            self._initialized = True

    async def log_chat_interaction(
        self,
        user_query: str,
        ai_response: str,
        metadata: Dict[str, Any]
    ) -> bool:
        """
        Log a chat interaction to Langfuse
        
        Args:
            user_query: The user's input message
            ai_response: The AI's response
            metadata: Additional context (user_id, thread_id, etc.)
            
        Returns:
            bool: True if logging successful, False otherwise
        """
        try:
            self._initialize_client()
            
            if not self.client:
                logger.debug("Langfuse client not available, skipping logging")
                return False

            # Run in thread pool to avoid blocking async operations
            await asyncio.get_event_loop().run_in_executor(
                None, 
                self._log_sync,
                user_query,
                ai_response,
                metadata
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to log chat interaction: {str(e)}")
            return False

    def _log_sync(self, user_query: str, ai_response: str, metadata: Dict[str, Any]):
        """Synchronous logging method to run in thread pool"""
        try:
            # Extract metadata
            user_id = metadata.get("user_id", "anonymous")
            thread_id = metadata.get("thread_id", "")
            chat_type = metadata.get("chat_type", "general")
            model_name = metadata.get("model_used", "custom-vllm")
            case_id = metadata.get("case_id")
            user_role = metadata.get("user_role")
            user_name = metadata.get("user_name", "Anonymous")
            participant_type = metadata.get("participant_type", "unknown")
            system_prompt = metadata.get("system_prompt", "")
            prompt_type = metadata.get("prompt_type", "unknown")
            
            if participant_type == "unknown":
                if user_role == "client":
                    participant_type = "client"
                elif user_role == "advisor":
                    participant_type = "advisor"
                elif metadata.get("role") == "assistant":
                    participant_type = "assistant"
            
            # RAG metadata
            rag_needed = metadata.get("rag_needed", False)
            rag_sources = metadata.get("rag_sources")
            rag_context_length = metadata.get("rag_context_length", 0)

            generation_metadata = {
                "user_id":user_id,
                "chat_type": chat_type,
                "case_id": case_id,
                "user_role": user_role,
                "thread_id": thread_id,
                "user_name": user_name,
                "participant_type": participant_type,
                "prompt_type": prompt_type,
                "timestamp": datetime.utcnow().isoformat(),
                "rag_needed": rag_needed,
                "rag_sources_count": len(rag_sources) if rag_sources else 0,
                "rag_context_length": rag_context_length,
                "rag_source_ids": [s.get("id") for s in rag_sources[:5]] if rag_sources else [],
            }
            
            # Structure input as chat format with full conversation history
            chat_input = []

            # If we have conversation messages from LangGraph, use them
            conversation_messages = metadata.get("conversation_messages", [])
            if conversation_messages:
                # Clean up duplicates and organize messages properly
                seen_messages = set()
                summary_content = ""

                for msg in conversation_messages:
                    msg_type = msg.__class__.__name__
                    content = getattr(msg, 'content', '').strip()

                    if not content:
                        continue

                    # Extract conversation summary if it's a SystemMessage with summary
                    if msg_type == "SystemMessage" and "[Previous Conversation Summary]" in content:
                        summary_content = content
                        logger.info(f"[LANGFUSE] Found conversation summary: {len(content)} chars")
                        continue

                    # Create a unique identifier for this message to avoid duplicates
                    msg_id = f"{msg_type}:{content[:100]}"
                    if msg_id in seen_messages:
                        continue
                    seen_messages.add(msg_id)

                    if msg_type == "SystemMessage":
                        chat_input.append({"role": "system", "content": content})
                    elif msg_type == "HumanMessage":
                        chat_input.append({"role": "user", "content": content})
                    elif msg_type == "AIMessage":
                        chat_input.append({"role": "assistant", "content": content})

                # Add conversation summary at the beginning if found
                if summary_content and chat_input:
                    # Insert after the first system message (if exists) or at the beginning
                    insert_index = 1 if chat_input and chat_input[0]["role"] == "system" else 0
                    chat_input.insert(insert_index, {
                        "role": "system",
                        "content": f"📋 {summary_content}"
                    })
                    logger.info(f"[LANGFUSE] Added conversation summary to chat_input at index {insert_index}")
                elif summary_content:
                    logger.warning(f"[LANGFUSE] Have summary_content but no chat_input to insert into")
                else:
                    logger.info(f"[LANGFUSE] No conversation summary found")

            else:
                # Fallback to old method
                if system_prompt:
                    chat_input.append({"role": "system", "content": system_prompt})
                chat_input.append({"role": "user", "content": user_query})
            
            with self.client.start_as_current_generation(
                name="ai_chat_interaction",
                model=model_name,
                input=chat_input,
                output=ai_response,
                metadata=generation_metadata
            ) as generation:
                # Update trace-level info (user_id, session_id belong here)    
                generation.update_trace(
                    user_id=user_id,
                    session_id=thread_id
                )
            
            
            # Flush to ensure data is sent
            self.client.flush()
            logger.debug(f"Successfully logged chat interaction for thread {thread_id}")
            
        except Exception as e:
            logger.error(f"Sync logging failed: {str(e)}")
            raise

    async def log_error(
        self,
        error: Exception,
        context: Dict[str, Any]
    ) -> bool:
        """
        Log errors to Langfuse for monitoring
        
        Args:
            error: The exception that occurred
            context: Additional context about the error
            
        Returns:
            bool: True if logging successful, False otherwise
        """
        try:
            self._initialize_client()
            
            if not self.client:
                return False

            await asyncio.get_event_loop().run_in_executor(
                None, 
                self._log_error_sync,
                error,
                context
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to log error: {str(e)}")
            return False

    def _log_error_sync(self, error: Exception, context: Dict[str, Any]):
        """Synchronous error logging"""
        try:
            # Create a span for the error using the correct API
            with self.client.start_as_current_span(
                name="chat_error"
            ) as span:
                
                # Update the span with error details
                span.update(
                    level="ERROR",
                    status_message=str(error),
                    user_id=context.get("user_id", "unknown"),
                    session_id=context.get("thread_id", "unknown"),
                    metadata={
                        "user_id": context.get("user_id", "unknown"),  # Also include in metadata
                        "thread_id": context.get("thread_id", "unknown"),  # Also include in metadata
                        "error_type": type(error).__name__,
                        "error_message": str(error),
                        "context": context,
                        "timestamp": datetime.utcnow().isoformat()
                    }
                )
            
            self.client.flush()
            logger.debug("Successfully logged error to Langfuse")
            
        except Exception as e:
            logger.error(f"Sync error logging failed: {str(e)}")
            raise

    def shutdown(self):
        """Cleanup resources"""
        try:
            if self.client:
                self.client.flush()
                logger.info("Langfuse service shutdown complete")
        except Exception as e:
            logger.error(f"Error during Langfuse shutdown: {str(e)}")


# Singleton instance
langfuse_service = LangfuseService()
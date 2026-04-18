from typing import Optional, Dict, List, Tuple
from sqlmodel import Session, select, func
from datetime import datetime, timedelta
from app.models.chat_message import ChatMessage
from app.models.conversation_summary import ConversationSummary
from app.core.services.prompt_loader import prompt_loader
from app.core.services.summary_cache import summary_cache
from app.core.encryption import decrypt_field, encrypt_field
from app.core.chat.vertex_ai import VertexAIService
from app.config.settings import settings
import logging

logger = logging.getLogger(__name__)

class SummaryService:
    def __init__(self, session: Session):
        self.session = session
        self.llm = VertexAIService()
        
    def get_summary_stats(self, thread_id: str, chat_type: str = "general") -> Tuple[int, int, bool]:
        """Get summary statistics using ORM operations"""
        try:
            # Get total message count for thread
            total_count = self.session.exec(
                select(func.count(ChatMessage.id)).where(ChatMessage.thread_id == thread_id)
            ).one()
            
            # Get unsummarized message count
            unsummarized_count = self.session.exec(
                select(func.count(ChatMessage.id)).where(
                    ChatMessage.thread_id == thread_id,
                    ChatMessage.summary_status == False
                )
            ).one()
            
            # Check if summary exists
            has_summary = self.session.exec(
                select(ConversationSummary).where(
                    ConversationSummary.thread_id == thread_id,
                    ConversationSummary.chat_type == chat_type
                )
            ).first() is not None
            
            return total_count, unsummarized_count, has_summary
                
        except Exception as e:
            logger.error(f"Error getting summary stats for thread {thread_id}: {str(e)}")
            return 0, 0, False
    
    def should_update_summary(self, thread_id: str, chat_type: str = "general") -> bool:
        """Check if summary needs updating using optimized stats query"""
        try:
            total_count, unsummarized_count, has_summary = self.get_summary_stats(thread_id, chat_type)
            
            # Simplified trigger conditions
            if not has_summary:
                # Create first summary after 10 messages
                return total_count >= 10
                
            # Update if 10+ new unsummarized messages
            return unsummarized_count >= 10

        except Exception as e:
            logger.error(f"Error checking summary update: {str(e)}")
            return False

    async def update_conversation_summary(self, thread_id: str, chat_type: str = "general") -> Optional[str]:
        """Update or create conversation summary"""
        try:
            # Get existing summary
            existing_summary = self.session.exec(
                select(ConversationSummary).where(ConversationSummary.thread_id == thread_id, ConversationSummary.chat_type == chat_type)
            ).first()

            # Get unsummarized messages
            unsummarized_messages = self.session.exec(
                select(ChatMessage).where(ChatMessage.thread_id == thread_id, ChatMessage.summary_status == False)
                .order_by(ChatMessage.created_at.asc())
            ).all()
                
            if not unsummarized_messages:
                decrypted_summary = await decrypt_field(existing_summary.summary_text) if existing_summary else None
                return decrypted_summary

            # Prepare conversation text
            decrypted_messages = []
            for msg in unsummarized_messages:
                decrypted_content = await decrypt_field(msg.content)
                decrypted_messages.append(f"{msg.role}: {decrypted_content}")
            conversation_text = "\n".join(decrypted_messages)

            # Get appropriate prompt
            if existing_summary:
                # Update existing summary
                prompt_template = prompt_loader.get_prompts()["prompts"]["summary"]["update_summary"]
                decrypted_existing_summary = await decrypt_field(existing_summary.summary_text)
                summary_prompt = prompt_template.format(
                    existing_summary=decrypted_existing_summary,
                    new_messages=conversation_text
                )
            else:
                # Create initial summary
                prompt_template = prompt_loader.get_prompts()["prompts"]["summary"]["initial_summary"]
                summary_prompt = prompt_template.format(
                    conversation_text=conversation_text
                )

            # Generate summary using custom Llama 3.2 3B model
            response_data = await self.llm.get_chat_response(
                query=summary_prompt,
                user_id="summary_service",
                conversation_id=f"summary_{thread_id}",
                max_tokens=512,
                temperature=0.3
            )
            new_summary = response_data.get("response", "")
                
            # Update or create summary record
            total_messages = self.session.exec(
                select(func.count(ChatMessage.id)).where(ChatMessage.thread_id == thread_id)
            ).one()
            

            if existing_summary:
                existing_summary.summary_text = await encrypt_field(new_summary)
                existing_summary.total_messages = total_messages
                existing_summary.summarized_messages = existing_summary.summarized_messages + len(unsummarized_messages)
                existing_summary.last_updated = datetime.utcnow()
            else:
                existing_summary = ConversationSummary(
                    thread_id=thread_id,
                    chat_type=chat_type,
                    summary_text=await encrypt_field(new_summary),
                    total_messages=total_messages,
                    summarized_messages=len(unsummarized_messages),
                )
                self.session.add(existing_summary)

            # Mark messages as summarized
            for message in unsummarized_messages:
                message.summary_status = True

            self.session.commit()
            
            # Cache the new summary
            summary_cache.set(thread_id, chat_type, new_summary)
            
            logger.info(f"Updated summary for thread {thread_id}: {len(unsummarized_messages)} new messages")
            return new_summary

        except Exception as e:
            logger.error(f"Error updating summary for thread {thread_id}: {str(e)}")
            self.session.rollback()
            return None

    async def get_cached_summary(self, thread_id: str) -> Optional[str]:
        """Get cached summary from database"""
        try:
            summary = self.session.exec(
                select(ConversationSummary).where(ConversationSummary.thread_id == thread_id)
            ).first()

            if summary:
                return await decrypt_field(summary.summary_text)
            return None

        except Exception as e:
            logger.error(f"Error getting cached summary for thread {thread_id}: {str(e)}")
            return None

    async def get_conversation_summary(self, thread_id: str, chat_type: str = "general") -> str:
        """Main method to get conversation summary with smart caching"""
        try:
            # Try memory cache first
            cached_summary = summary_cache.get(thread_id, chat_type)
            if cached_summary:
                logger.debug(f"Returning cached summary for thread {thread_id}")
                return cached_summary
            
            # Check if summary needs updating
            if self.should_update_summary(thread_id, chat_type):
                logger.info(f"Updating summary for thread {thread_id}")
                summary = await self.update_conversation_summary(thread_id, chat_type)
                if summary:
                    return summary

            # Return database cached summary
            db_cached_summary = await self.get_cached_summary(thread_id)
            if db_cached_summary:
                # Cache in memory for future requests
                summary_cache.set(thread_id, chat_type, db_cached_summary)
                return db_cached_summary
            
            return "No conversation history found or insufficient messages for summary."

        except Exception as e:
            logger.error(f"Error get_conversation_summary for thread {thread_id}: {str(e)}")
            return f"Unable to generate summary:{str(e)}"

    async def get_case_summary(self, case_id: str) -> str:
        """Get client conversation summary for a case using case_id"""
        try:
            # Construct client thread_id from case_id
            client_thread_id = f"case-{case_id}-client"
            
            # Get the client's conversation summary
            summary = await self.get_conversation_summary(client_thread_id, "case")
            
            if summary and summary != "No conversation history found or insufficient messages for summary.":
                return summary
            else:
                return "No conversation summary available for this case."
                
        except Exception as e:
            logger.error(f"Error getting case summary for case {case_id}: {str(e)}")
            return "Unable to retrieve conversation summary for this case."
from typing import Dict, List, Optional, TypedDict, Annotated, Any
from datetime import datetime
from uuid import UUID
import operator
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from app.core.services.summary_service import SummaryService
from app.core.services.summary_queue import summary_queue
from app.core.encryption import encrypt_field_sync, decrypt_field_sync
from app.core.chat.vertex_ai import VertexAIService
from app.core.rag.pipeline import RAGPipeline
from sqlmodel import Session, select
from app.models.chat_message import ChatMessage
from app.models.user import User
from app.models.case import Case
from app.models.conversation_summary import ConversationSummary
from app.config.settings import settings
from app.core.services.prompt_loader import prompt_loader
from app.core.services.langfuse_service import langfuse_service
import logging

logger = logging.getLogger(__name__)

# Define the state for our graph
class ChatState(TypedDict):
    messages: Annotated[List, operator.add]
    user_id: Optional[str]
    user_role: Optional[str]
    thread_id: str
    chat_type: str
    case_id: Optional[UUID]
    cookie_id: Optional[str]
    current_query: str
    response: Optional[str]
    context: Optional[Dict[str, Any]]
    needs_summary_update: Optional[bool]
    rag_context: Optional[str]
    rag_sources: Optional[List[Dict[str, Any]]]
    rag_needed: Optional[bool]

class LangGraphChatService:
    def __init__(self, session: Session):
        self.session = session
        self.memory = MemorySaver()

        # Initialize custom VLLM endpoint
        self.llm = VertexAIService()

        # Initialize RAG pipeline
        self.rag_pipeline = RAGPipeline(vertex_service=self.llm)

        #create a graph
        self.graph = self._create_graph()

    def _create_graph(self) -> StateGraph:
        """Create the LangGraph workflow with RAG integration"""
        workflow = StateGraph(ChatState)

        #Add nodes
        workflow.add_node("load_context", self._load_context)
        workflow.add_node("process_query", self._process_query)
        workflow.add_node("detect_rag", self._detect_rag)
        workflow.add_node("retrieve_context", self._retrieve_context)
        workflow.add_node("generate_response", self._generate_response)
        workflow.add_node("save_conversation", self._save_conversation)

        #Add edges
        workflow.set_entry_point("load_context")
        workflow.add_edge("load_context", "process_query")
        workflow.add_edge("process_query", "detect_rag")
        workflow.add_conditional_edges(
            "detect_rag",
            self._should_retrieve,
            {
                "retrieve": "retrieve_context",
                "skip": "generate_response",
            },
        )
        workflow.add_edge("retrieve_context", "generate_response")
        workflow.add_edge("generate_response", "save_conversation")
        workflow.add_edge("save_conversation", END)

        return workflow.compile(checkpointer=self.memory)

    async def _detect_rag(self, state: ChatState) -> ChatState:
        """Detect whether the query needs RAG retrieval."""
        from app.core.rag.query_detector import detect_rag_need

        try:
            needs_rag = await detect_rag_need(
                query=state["current_query"],
                chat_type=state["chat_type"],
                vertex_service=self.llm,
            )
            state["rag_needed"] = needs_rag
            logger.info(f"[RAG] Detection result: rag_needed={needs_rag}")
        except Exception as e:
            logger.error(f"[RAG] Detection failed: {e}, defaulting to False")
            state["rag_needed"] = False
        return state

    def _should_retrieve(self, state: ChatState) -> str:
        """Conditional edge: route to retrieval or skip."""
        if state.get("rag_needed"):
            return "retrieve"
        return "skip"

    async def _retrieve_context(self, state: ChatState) -> ChatState:
        """Run the full RAG pipeline and store context in state."""
        try:
            # Build chat history for context
            chat_history = []
            for msg in state.get("messages", []):
                msg_type = msg.__class__.__name__
                if msg_type == "HumanMessage":
                    chat_history.append({"role": "user", "content": msg.content})
                elif msg_type == "AIMessage":
                    chat_history.append({"role": "assistant", "content": msg.content})

            result = await self.rag_pipeline.run(
                query=state["current_query"],
                chat_history=chat_history[-5:] if chat_history else None,
                chat_type=state["chat_type"],
                skip_detection=True,  # Already detected
            )

            if result.context and result.context.context_text:
                state["rag_context"] = result.context.context_text
                state["rag_sources"] = result.context.sources
                logger.info(
                    f"[RAG] Retrieved {len(result.context.sources)} sources "
                    f"({result.latency_ms:.0f}ms)"
                )
            else:
                state["rag_context"] = None
                state["rag_sources"] = None
                logger.info("[RAG] No context retrieved")

        except Exception as e:
            logger.error(f"[RAG] Retrieval failed: {e}")
            state["rag_context"] = None
            state["rag_sources"] = None

        return state
    
    def _load_context(self, state: ChatState) -> ChatState:
        """Load conversation history and context"""
        thread_id = state["thread_id"]
        chat_type = state["chat_type"]

        logger.info(f"[QUALIFICATION TRACE] Loading context for thread_id={thread_id}, chat_type={chat_type}")

        # Load previous messages from database
        if chat_type == "general":
            message = self._load_general_chat_history(thread_id)
        else:
            message = self._load_case_chat_history(state.get("case_id"), thread_id)

        logger.info(f"[QUALIFICATION TRACE] Loaded {len(message)} historical messages")

        # Convert to LangChain messages
        langchain_messages = []

        # Add system message with context
        context = {
            "thread_id": thread_id,
            "user_id": state.get("user_id"),
            "chat_type": chat_type
        }

        if thread_id.startswith("anon-"):
            logger.info(f"[QUALIFICATION TRACE] Detected anonymous thread, loading qualification system message")
            system_message = self._get_qualification_system_message(thread_id)
            logger.info(f"[QUALIFICATION TRACE] Qualification system message loaded: {len(system_message)} chars, preview: {system_message[:200]}...")
        else:
            logger.info(f"[QUALIFICATION TRACE] Loading standard system message for chat_type={chat_type}")
            system_message = self._get_system_message(chat_type, context)
            logger.info(f"[QUALIFICATION TRACE] System message loaded: {len(system_message)} chars")
        langchain_messages.append(SystemMessage(content=system_message))

        # Get conversation summary if available  
        summary_record = self.session.exec(
            select(ConversationSummary)
            .where(ConversationSummary.thread_id == thread_id, ConversationSummary.chat_type == chat_type)
        ).first()
        
        if summary_record and len(message) > 10:
            # Add summary context for older messages
            decrypted_summary = decrypt_field_sync(summary_record.summary_text)
            summary_context = f"\n[Previous Conversation Summary]:\n{decrypted_summary}\n\n[Recent Messages]:"
            langchain_messages.append(SystemMessage(content=summary_context))

        # Add conversation history (last 10 messages)
        for msg in message[-10:]:
            decrypted_content = decrypt_field_sync(msg.content)
            if msg.role == "user":
                langchain_messages.append(HumanMessage(content=decrypted_content))
            elif msg.role == "assistant":
                langchain_messages.append(AIMessage(content=decrypted_content))

        state["messages"] = langchain_messages
        return state

    def _process_query(self, state: ChatState) -> ChatState:
        """Process the current query with context"""
        # Add current query to messages
        state["messages"].append(HumanMessage(content=state["current_query"]))

        # Add any additional context based on chat type
        if state["chat_type"] == "case" and state.get("case_id"):
            case_context = self._get_case_context(state["case_id"])
            if case_context:
                state["context"] = {"case_info": case_context}
        
        return state
    
    async def _generate_response(self, state: ChatState) -> ChatState:
        """Generate AI response using the custom VLLM endpoint"""
        try:
            logger.info(f"[QUALIFICATION TRACE] Generating response for thread_id={state['thread_id']}")
            logger.info(f"[QUALIFICATION TRACE] Total messages in state: {len(state['messages'])}")

            # Log message types for debugging
            system_message = None
            for idx, msg in enumerate(state["messages"]):
                msg_type = msg.__class__.__name__
                content_preview = msg.content[:100] if hasattr(msg, 'content') else 'no content'
                logger.info(f"[QUALIFICATION TRACE] Message[{idx}]: type={msg_type}, preview={content_preview}...")

                # Extract system message
                if isinstance(msg, SystemMessage):
                    system_message = msg.content
                    logger.info(f"[QUALIFICATION TRACE] Extracted SystemMessage: {len(system_message)} chars")

            # Convert messages to a single query string for the custom endpoint
            query = ""
            for msg in state["messages"]:
                if isinstance(msg, HumanMessage):
                    query = msg.content  # Use the latest human message as query
                    break

            if not query:
                query = state["current_query"]

            logger.info(f"[QUALIFICATION TRACE] Extracted query for model: {query[:100]}...")

            if system_message:
                logger.info(f"[QUALIFICATION TRACE] Passing SystemMessage to model ({len(system_message)} chars)")
            else:
                logger.warning(f"[QUALIFICATION TRACE] WARNING: No SystemMessage found to pass to model")

            # Call custom VertexAI service with full messages + RAG context
            response_data = await self.llm.get_chat_response(
                query=query,
                user_id=state.get("user_id", "anonymous"),
                conversation_id=state["thread_id"],
                max_tokens=756,
                temperature=0.3,
                system_message=system_message,
                messages=state["messages"],
                rag_context=state.get("rag_context"),
            )

            logger.info(f"[QUALIFICATION TRACE] Model response received: {response_data.get('response', '')[:100]}...")
            
            content = response_data.get("response", "")
            state["response"] = content
            state["messages"].append(AIMessage(content=content))
            
            # Log to Langfuse - use the actual current query, not extracted query
            actual_user_input = state["current_query"]
            await self._log_to_langfuse(state, actual_user_input, content)
            
        except Exception as e:
            logger.error(f"Error generating response: {str(e)}")
            state["response"] = "I apologize, but our AI service is currently unavailable. Please try again later or contact support if the issue persists."
            state["messages"].append(AIMessage(content=state["response"]))
            
            # Log error to Langfuse
            await self._log_error_to_langfuse(e, state)
            
        return state
            
    def _save_conversation(self, state: ChatState) -> ChatState:
        """Save the conversation to database"""
        try:
            thread_id = state["thread_id"]
            user_id = state.get("user_id")

            #Save user message
            user_message = ChatMessage(
                chat_type=state["chat_type"],
                case_id=state.get("case_id"),
                user_id=UUID(user_id) if user_id else None,
                user_role=state.get("user_role"),
                thread_id=thread_id,
                cookie_id=state.get("cookie_id"),
                role="user",
                content=encrypt_field_sync(state["current_query"]),
                conversation_id=thread_id,
                model_used="custom-vllm",
                created_at=datetime.utcnow()
            )
            self.session.add(user_message)

            #Save AI response
            ai_message = ChatMessage(
                chat_type=state["chat_type"],
                case_id=state.get("case_id"),
                user_id=UUID(user_id) if user_id else None,
                user_role=state.get("user_role"),
                thread_id=thread_id,
                cookie_id=state.get("cookie_id"),
                role="assistant",
                content=encrypt_field_sync(state["response"]),
                conversation_id=thread_id,
                model_used="custom-vllm",
                created_at=datetime.utcnow()
            )
            self.session.add(ai_message)
            
            self.session.commit()
            
            # Store summary update request in state to be processed later
            state["needs_summary_update"] = True
            
        except Exception as e:
            logger.error(f"Error saving conversation: {str(e)}")
            self.session.rollback()
        
        return state

        
    def _get_system_message(self, chat_type: str, context: Optional[Dict] = None) -> str:
        """Get appropriate system message based on chat type"""
        try:
            # For general chat, simple logic: check if user has cases
            if chat_type == "general" and context:
                user_id = context.get("user_id")

                # If user has cases, they're already qualified → use normal chat
                if user_id and self._user_has_cases(user_id):
                    logger.info(f"[QUALIFICATION TRACE] User {user_id} has cases, using normal chat")
                    message = prompt_loader.get_system_message("general")
                    return message

                # If user has no cases → ask qualification questions
                logger.info(f"[QUALIFICATION TRACE] User has no cases, loading qualification prompts")
                prompts = prompt_loader.get_prompts()
                qual_prompts = prompts.get("prompts", {}).get("client_qualification", {})
                qualification_message = qual_prompts.get("system_message", "")

                if qualification_message:
                    logger.info(f"[QUALIFICATION TRACE] Successfully loaded qualification system message: {len(qualification_message)} characters")
                    logger.info(f"[QUALIFICATION TRACE] Qualification message preview: {qualification_message[:300]}...")
                    return qualification_message
                else:
                    # Fallback to base message if qualification not found
                    logger.warning("[QUALIFICATION TRACE] Qualification message not found, falling back to base message")
                    message = prompt_loader.get_system_message(chat_type)
                    return message
            else:
                # For non-general chat types, use the standard system message
                logger.info(f"[QUALIFICATION TRACE] Loading system message for chat_type: {chat_type}")
                message = prompt_loader.get_system_message(chat_type)
                logger.info(f"[QUALIFICATION TRACE] Successfully loaded system message: {len(message)} characters")
                return message
        except Exception as e:
            logger.error(f"Error loading system message from GCS: {str(e)}")
            logger.error(f"Chat type: {chat_type}, Bucket: {prompt_loader.bucket_name}, File: {prompt_loader.file_name}")
            raise
    
    def _user_has_cases(self, user_id: str) -> bool:
        """Check if user already has cases (already qualified)"""
        try:
            from app.models.case import Case
            from uuid import UUID
            
            user_uuid = UUID(user_id)
            cases = self.session.exec(
                select(Case).where(Case.client_id == user_uuid)
            ).all()
            
            has_cases = len(cases) > 0
            logger.info(f"User {user_id} has {len(cases)} cases")
            return has_cases
        except Exception as e:
            logger.error(f"Error checking user cases: {str(e)}")
            return False
    
    
    def _get_qualification_system_message(self, thread_id: str) -> str:
        """Get qualification system message for anonymous users"""
        try:
            logger.info(f"[QUALIFICATION TRACE] Getting qualification system message for anonymous thread: {thread_id}")
            prompts = prompt_loader.get_prompts()
            qual_prompts = prompts.get("prompts", {}).get("client_qualification", {})

            logger.info(f"[QUALIFICATION TRACE] Loaded qualification prompts from yaml: {list(qual_prompts.keys())}")

            # Check if user was already assessed as not qualified
            last_ai_message = self.session.exec(
                select(ChatMessage).where(
                    ChatMessage.thread_id == thread_id,
                    ChatMessage.role == "assistant"
                ).order_by(ChatMessage.created_at.desc())
            ).first()

            # Check if user was already assessed as not qualified (flexible detection)
            is_not_qualified = False
            if last_ai_message:
                decrypted_content = decrypt_field_sync(last_ai_message.content)
                content = decrypted_content.upper() if decrypted_content else ""
                not_qualified_indicators = [
                    "QUALIFIED: NO", "QUALIFIED NO", "NOT QUALIFIED",
                    "DO NOT QUALIFY", "CANNOT HELP", "NOT SUITABLE",
                    "NOT A GOOD FIT", "OUTSIDE OUR SCOPE", "NOT ELIGIBLE"
                ]

                is_not_qualified = any(indicator in content for indicator in not_qualified_indicators)
                logger.info(f"[QUALIFICATION TRACE] Previous qualification status: is_not_qualified={is_not_qualified}")

            if last_ai_message and is_not_qualified:
                # Return not qualified message
                not_qual_msg = qual_prompts.get("not_qualified_message", "How can I help you today?")
                logger.info(f"[QUALIFICATION TRACE] Returning not_qualified_message: {not_qual_msg[:100]}...")
                return not_qual_msg

            # Return qualification system message
            qual_system_msg = qual_prompts.get("system_message", self._get_system_message("general"))
            logger.info(f"[QUALIFICATION TRACE] Returning qualification system_message: {len(qual_system_msg)} chars")
            logger.info(f"[QUALIFICATION TRACE] Qualification system message preview: {qual_system_msg[:300]}...")
            return qual_system_msg
            
        except Exception as e:
            logger.error(f"Error getting qualification system message: {str(e)}")
            return self._get_system_message("general")
            
    def _load_general_chat_history(self, thread_id: str) -> List[ChatMessage]:
        """Load general chat history from database"""
        statement = select(ChatMessage).where(
            ChatMessage.thread_id == thread_id,
            ChatMessage.chat_type == "general"
        ).order_by(ChatMessage.created_at.asc())

        return self.session.exec(statement).all()

    def _load_case_chat_history(self, case_id: Optional[UUID], thread_id: str) -> List[ChatMessage]:
        """Load case-specific chat history from database with role-based filtering"""
        if not case_id:
            return []

        statement = select(ChatMessage).where(
            ChatMessage.case_id == case_id,
            ChatMessage.thread_id == thread_id,
            ChatMessage.chat_type.in_(["case", "case_context"])
        ).order_by(ChatMessage.created_at.asc())

        return self.session.exec(statement).all()
    
    def _get_case_context(self, case_id: UUID) -> Optional[Dict]:
        """Get case context information"""
        try:
            case = self.session.get(Case, case_id)
            if not case:
                return None
            
            return {
                "case_number": getattr(case, 'case_number', ''),
                "status": getattr(case, 'status', ''),
                "created_at": case.created_at.isoformat(),
                "description": getattr(case, 'description', ''),
            }
        except Exception as e:
            logger.error(f"Error getting case context: {str(e)}")
            return None

    async def chat(
        self,
        query: str,
        thread_id: str,
        chat_type: str = "general",
        user_id: Optional[str] = None,
        user_role: Optional[str] = None,
        case_id: Optional[UUID] = None,
        cookie_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Main chat method using LangGraph"""

        # Create initial state
        initial_state = ChatState(
            messages=[],
            user_id=user_id,
            user_role=user_role,
            thread_id=thread_id,
            chat_type=chat_type,
            case_id=case_id,
            cookie_id=cookie_id,
            current_query=query,
            response=None,
            context=None,
            rag_context=None,
            rag_sources=None,
            rag_needed=None,
        )
        
        # Run the graph with memory
        config = {"configurable": {"thread_id": thread_id}}
        final_state = await self.graph.ainvoke(initial_state, config)
        
        # Trigger summary update if needed (async operation)
        if final_state.get("needs_summary_update"):
            try:
                await summary_queue.add_update_request(
                    thread_id=thread_id,
                    chat_type=chat_type,
                    priority=2  # Higher priority for active conversations
                )
                logger.info(f"Summary update request queued for thread {thread_id}")
            except Exception as e:
                logger.error(f"Failed to queue summary update for thread {thread_id}: {str(e)}")

        return {
            "response": final_state["response"],
            "thread_id": thread_id,
            "conversation_id": thread_id,
            "message_count": len(final_state["messages"])
        }

    async def get_conversation_summary(self, thread_id: str) -> str:
        """Get conversation summary using the new smart summary service"""
        summary_service = SummaryService(self.session)
        
        # Determine chat type from thread_id
        chat_type = "case" if thread_id.startswith("case-") else "general"

        return await summary_service.get_conversation_summary(thread_id, chat_type)

    async def _log_to_langfuse(self, state: ChatState, user_query: str, ai_response: str):
        """Log successful chat interaction to Langfuse"""
        try:
            user_name = "Anonymous"
            if state.get("user_id"):
                user = self.session.get(User, state.get("user_id"))
                if user:
                    user_name = f"{user.first_name} {user.last_name}".strip() or user.email or "User"
                    
            system_prompt = ""
            prompt_type = "unknown"
            
            try:
                for msg in state.get("messages", []):
                    if hasattr(msg, 'content') and hasattr(msg, '__class__'):
                        if msg.__class__.__name__ == "SystemMessage":
                            system_prompt = msg.content
                            if "qualification" in system_prompt.lower():
                                prompt_type = "qualification"
                            elif state["chat_type"] == "case":
                                prompt_type = "case"
                            else:
                                prompt_type = "general"
                            break
            except Exception as e:
                logger.error(f"Error extracting system prompt: {str(e)}")
            
            metadata = {
                "user_id": state.get("user_id"),
                "thread_id": state["thread_id"],
                "chat_type": state["chat_type"],
                "case_id": state.get("case_id"),
                "user_role": state.get("user_role"),
                "model_used": "custom-vllm",
                "user_name": user_name,
                "role": "assistant",
                "system_prompt": system_prompt,
                "prompt_type": prompt_type,
                "conversation_messages": state.get("messages", []),
                "rag_needed": state.get("rag_needed", False),
                "rag_sources": state.get("rag_sources"),
                "rag_context_length": len(state.get("rag_context", "") or ""),
            }
            
            await langfuse_service.log_chat_interaction(
                user_query=user_query,
                ai_response=ai_response,
                metadata=metadata
            )
            
        except Exception as e:
            logger.error(f"Failed to log to Langfuse: {str(e)}")
            # Don't re-raise - logging failure shouldn't break chat

    async def _log_error_to_langfuse(self, error: Exception, state: ChatState):
        """Log errors to Langfuse for monitoring"""
        try:
            context = {
                "user_id": state.get("user_id"),
                "thread_id": state["thread_id"],
                "chat_type": state["chat_type"],
                "case_id": str(state.get("case_id")) if state.get("case_id") else None,
                "user_role": state.get("user_role"),
                "current_query": state.get("current_query")
            }
            
            await langfuse_service.log_error(error, context)
            
        except Exception as e:
            logger.error(f"Failed to log error to Langfuse: {str(e)}")
            # Don't re-raise - logging failure shouldn't break chat

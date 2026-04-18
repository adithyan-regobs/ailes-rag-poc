from fastapi import APIRouter, HTTPException, Depends, Header, Request, Response
from pydantic import BaseModel
from typing import Optional
from uuid import UUID, uuid4
from sqlmodel import Session, select
from app.database.session import get_db
from app.core.services.langgraph_chat_service import LangGraphChatService
from app.core.chat.vertex_ai import VertexAIService
from app.core.services.chat_service import ChatService, ChatHistoryResponse
from app.database.repositories.case_repository import CaseRepository
from app.models.user import User
from app.models.enums import UserRole
from app.models.case import Case
from app.models.chat_message import ChatMessage
from app.core.dependencies import get_current_user
from app.core.encryption import decrypt_field
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

class ChatRequest(BaseModel):
    query: str
    conversation_id: Optional[str] = None
    use_langgraph: Optional[bool] = True

class ChatResponse(BaseModel):
    response: str
    conversation_id: str
    thread_id: str
    message_count: Optional[int] = None

@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    req: Request,
    response: Response,
    session: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    x_cookie_id: Optional[str] = Header(None, alias="X-Cookie-ID")
):
    """
    General chat endpoint with database storage and session management
    """
    try:
        # Determine user context
        user_id = None
        user_role = None
        thread_id = None
        
        if x_user_id:
            # Get authenticated user
            statement = select(User).where(User.clerk_id == x_user_id)
            user = session.exec(statement).first()
            if user:
                user_id = str(user.id)
                user_role = user.role.value
                thread_id = f"user-{user.id}"
                logger.info(f"Authenticated user chat: {user.id}")
        else:
            # Anonymous user - use or create cookie
            if not x_cookie_id:
                x_cookie_id = str(uuid4())
                response.headers["X-Cookie-ID"] = x_cookie_id
                logger.info(f"Created new cookie ID: {x_cookie_id}")
            
            thread_id = f"anon-{x_cookie_id}"
            logger.info(f"Anonymous chat with thread: {thread_id}")

        if request.use_langgraph:
            # Use LangGraph service for context-aware chat
            langgraph_service = LangGraphChatService(session)
            result = await langgraph_service.chat(
                query=request.query,
                thread_id=thread_id,
                chat_type="general",
                user_id=user_id,
                user_role=user_role,
                cookie_id=x_cookie_id if not user_id else None
            )
            
            return ChatResponse(
                response=result["response"],
                conversation_id=result["conversation_id"],
                thread_id=result["thread_id"],
                message_count=result.get("message_count")
            )
        else:
            # Fallback to original chat service
            chat_service = ChatService(session)
            
            # Save user message
            await chat_service.save_general_chat_message(
                content=request.query,
                role="user",
                user_id=UUID(user_id) if user_id else None,
                user_role=user_role,
                thread_id=thread_id,
                cookie_id=x_cookie_id if not user_id else None,
                session_id=str(uuid4()),
                conversation_id=request.conversation_id
            )
            
            # Get AI response
            vertex_service = VertexAIService()
            response_data = await vertex_service.get_chat_response(
                query=request.query,
                user_id=thread_id,
                conversation_id=request.conversation_id or thread_id,
                max_tokens=756,
                temperature=0.8
            )
            
            # Save assistant response
            await chat_service.save_general_chat_message(
                content=response_data["response"],
                role="assistant",
                user_id=UUID(user_id) if user_id else None,
                user_role=user_role,
                thread_id=thread_id,
                cookie_id=x_cookie_id if not user_id else None,
                session_id=str(uuid4()),
                conversation_id=response_data["conversation_id"]
            )
            
            return ChatResponse(
                response=response_data["response"],
                conversation_id=response_data["conversation_id"],
                thread_id=thread_id
            )
        
    except Exception as e:
        logger.error(f"Chat error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Chat service unavailable: {str(e)}"
        )

@router.post("/chat/case/{case_id}", response_model=ChatResponse)
async def case_chat(
    case_id: UUID,
    request: ChatRequest,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Case-specific chat with authentication required
    """
    try:
        # Generate role-based thread_id
        if current_user.role == UserRole.CLIENT:
            thread_id = f"case-{case_id}-client"
        elif current_user.role == UserRole.ADVISOR:
            thread_id = f"case-{case_id}-advisor"
        else:
            logger.error(f"Unknown user role in case_chat: '{current_user.role}' (value: '{current_user.role.value}', type: {type(current_user.role)}) for case {case_id}. Expected: {UserRole.CLIENT} or {UserRole.ADVISOR}")
            raise HTTPException(status_code=400, detail=f"Invalid user role: {current_user.role}")
        
        if request.use_langgraph:
            # Use LangGraph service for context-aware case chat
            langgraph_service = LangGraphChatService(session)
            result = await langgraph_service.chat(
                query=request.query,
                thread_id=thread_id,
                chat_type="case",
                user_id=str(current_user.id),
                user_role=current_user.role.value,
                case_id=case_id,
                cookie_id=None  # Case chats are always authenticated, no cookie needed
            )
            
            return ChatResponse(
                response=result["response"],
                conversation_id=result["conversation_id"],
                thread_id=result["thread_id"],
                message_count=result.get("message_count")
            )
        else:
            # Fallback to original chat service
            chat_service = ChatService(session)
            
            # Save user message
            await chat_service.save_case_chat_message(
                case_id=case_id,
                content=request.query,
                role="user",
                user_id=current_user.id,
                user_role=current_user.role.value,
                session_id=str(uuid4()),
                conversation_id=request.conversation_id
            )
            
            # Get AI response with case context
            vertex_service = VertexAIService()
            response_data = await vertex_service.get_chat_response(
                query=request.query,
                user_id=str(current_user.id),
                conversation_id=request.conversation_id or thread_id,
                max_tokens=756,
                temperature=0.8
            )
            
            # Save assistant response
            await chat_service.save_case_chat_message(
                case_id=case_id,
                content=response_data["response"],
                role="assistant",
                user_id=current_user.id,
                user_role=current_user.role.value,
                session_id=str(uuid4()),
                conversation_id=response_data["conversation_id"]
            )
            
            return ChatResponse(
                response=response_data["response"],
                conversation_id=response_data["conversation_id"],
                thread_id=thread_id
            )
        
    except PermissionError as e:
        logger.error(f"Permission error: {str(e)}")
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        logger.error(f"Case chat error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Case chat service unavailable: {str(e)}"
        )

@router.get("/chat/history/general", response_model=ChatHistoryResponse)
async def get_general_chat_history(
    limit: int = 20,
    offset: int = 0,
    session: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    x_cookie_id: Optional[str] = Header(None, alias="X-Cookie-ID")
):
    """Get general chat history for current user/session"""
    chat_service = ChatService(session)
    
    # Determine thread_id
    thread_id = None
    if x_user_id:
        statement = select(User).where(User.clerk_id == x_user_id)
        user = session.exec(statement).first()
        if user:
            thread_id = f"user-{user.id}"
    elif x_cookie_id:
        thread_id = f"anon-{x_cookie_id}"
    
    if not thread_id:
        raise HTTPException(status_code=400, detail="No user or session identified")
    
    return await chat_service.get_general_chat_history(thread_id, limit, offset)

@router.get("/chat/history/case/{case_id}", response_model=ChatHistoryResponse)
async def get_case_chat_history(
    case_id: UUID,
    include_context: bool = True,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get case chat history with optional general context"""
    chat_service = ChatService(session)
    
    if include_context:
        return await chat_service.get_case_chat_with_context(case_id, current_user.id, current_user.role.value, True, limit, offset)
    else:
        return await chat_service.get_case_chat_history(case_id, current_user.id, current_user.role.value, limit, offset)

@router.post("/chat/migrate")
async def migrate_anonymous_chat(
    anonymous_thread_id: str,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Migrate anonymous chat history after signup - checks for qualification
    """
    try:
        chat_service = ChatService(session)
        
        # Check if the last AI message contains qualification decision
        last_ai_message = session.exec(
            select(ChatMessage).where(
                ChatMessage.thread_id == anonymous_thread_id,
                ChatMessage.role == "assistant"
            ).order_by(ChatMessage.created_at.desc())
        ).first()
        
        qualified = False
        if last_ai_message and last_ai_message.content:
            decrypted_content = await decrypt_field(last_ai_message.content)
            content = decrypted_content.upper() if decrypted_content else ""
            
            # More flexible qualification detection
            qualified_indicators = [
                "QUALIFIED: YES", "QUALIFIED YES", "YOU ARE QUALIFIED", 
                "YOU QUALIFY", "ELIGIBLE FOR", "ACCEPT YOUR CASE",
                "CAN HELP YOU", "SUITABLE FOR OUR SERVICES", "GOOD FIT"
            ]
            
            not_qualified_indicators = [
                "QUALIFIED: NO", "QUALIFIED NO", "NOT QUALIFIED", 
                "DO NOT QUALIFY", "CANNOT HELP", "NOT SUITABLE",
                "NOT A GOOD FIT", "OUTSIDE OUR SCOPE", "NOT ELIGIBLE"
            ]
            
            # Check for qualified indicators
            for indicator in qualified_indicators:
                if indicator in content:
                    qualified = True
                    break
            
            # Check for not qualified indicators (takes precedence)
            for indicator in not_qualified_indicators:
                if indicator in content:
                    qualified = False
                    break
        
        if qualified:
            # Create case and migrate to case
            case_repo = CaseRepository(session)
            case_number = case_repo.get_next_case_number()
            
            case = Case(
                case_number=case_number,
                client_id=current_user.id,
                status="open",
                case_type="general",  # Can be updated later
                title="Case from qualification",
                description="Automatically created case from qualification process"
            )
            session.add(case)
            session.commit()
            
            # Migrate anonymous chat directly to case
            count = await chat_service.migrate_anonymous_to_case(
                anonymous_thread_id=anonymous_thread_id,
                user_id=current_user.id,
                user_role=current_user.role.value,
                case_id=case.id
            )
            
            return {
                "status": "success",
                "qualified": True,
                "migrated_messages": count,
                "case_created": str(case.id),
                "thread_id": anonymous_thread_id  # SAME THREAD_ID
            }
        else:
            # Not qualified - migrate to general chat
            count = await chat_service.migrate_anonymous_to_user(
                anonymous_thread_id=anonymous_thread_id,
                user_id=current_user.id,
                user_role=current_user.role.value
            )
            
            return {
                "status": "success",
                "qualified": False,
                "migrated_messages": count,
                "thread_id": anonymous_thread_id  # SAME THREAD_ID
            }
        
    except Exception as e:
        logger.error(f"Migration error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to migrate chat history: {str(e)}"
        )

@router.post("/chat/migrate-to-case/{case_id}")
async def migrate_chat_to_case(
    case_id: UUID,
    include_general_chats: bool = True,
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Migrate user's general chat history to a specific case
    Called when a case is created
    """
    try:
        chat_service = ChatService(session)
        
        count = await chat_service.migrate_general_chat_to_case(
            user_id=current_user.id,
            case_id=case_id,
            user_role=current_user.role.value,
            include_general_chats=include_general_chats
        )
        
        return {
            "status": "success",
            "migrated_messages": count,
            "case_id": str(case_id)
        }
        
    except Exception as e:
        logger.error(f"Case migration error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to migrate chat to case: {str(e)}"
        )

@router.post("/chat/migrate-user-to-case")
async def migrate_user_general_to_case(
    session: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Migrate logged-in user's general messages to case when they qualify
    Checks last AI message for qualification and creates case if qualified
    """
    try:
        chat_service = ChatService(session)
        
        # Get user's general messages to check qualification
        user_thread_id = f"user-{current_user.id}"
        last_ai_message = session.exec(
            select(ChatMessage).where(
                ChatMessage.thread_id == user_thread_id,
                ChatMessage.chat_type == "general",
                ChatMessage.role == "assistant"
            ).order_by(ChatMessage.created_at.desc())
        ).first()
        
        qualified = False
        if last_ai_message and last_ai_message.content:
            decrypted_content = await decrypt_field(last_ai_message.content)
            content = decrypted_content.upper() if decrypted_content else ""
            
            qualified_indicators = [
                "QUALIFIED: YES", "QUALIFIED YES", "YOU ARE QUALIFIED", 
                "YOU QUALIFY", "ELIGIBLE FOR", "ACCEPT YOUR CASE",
                "CAN HELP YOU", "SUITABLE FOR OUR SERVICES", "GOOD FIT"
            ]
            
            not_qualified_indicators = [
                "QUALIFIED: NO", "QUALIFIED NO", "NOT QUALIFIED", 
                "DO NOT QUALIFY", "CANNOT HELP", "NOT SUITABLE",
                "NOT A GOOD FIT", "OUTSIDE OUR SCOPE", "NOT ELIGIBLE"
            ]
            
            for indicator in qualified_indicators:
                if indicator in content:
                    qualified = True
                    break
            
            for indicator in not_qualified_indicators:
                if indicator in content:
                    qualified = False
                    break
        
        if qualified:
            # Create case
            case_repo = CaseRepository(session)
            case_number = case_repo.get_next_case_number()
            
            case = Case(
                case_number=case_number,
                client_id=current_user.id,
                status="open",
                case_type="general",
                title="Case from user qualification",
                description="Automatically created case from user qualification process"
            )
            session.add(case)
            session.commit()
            
            # Migrate general messages to case
            count = await chat_service.migrate_general_chat_to_case(
                user_id=current_user.id,
                case_id=case.id,
                user_role=current_user.role.value,
                include_general_chats=True
            )
            
            # Clear general chat messages after successful migration to prevent confusion
            user_thread_id = f"user-{current_user.id}"
            try:
                # Delete general chat messages for this user
                general_messages = session.exec(
                    select(ChatMessage).where(
                        ChatMessage.user_id == current_user.id,
                        ChatMessage.chat_type == "general",
                        ChatMessage.thread_id == user_thread_id
                    )
                ).all()
                
                for msg in general_messages:
                    session.delete(msg)
                
                session.commit()
                logger.info(f"Cleared {len(general_messages)} general chat messages for user {current_user.id}")
            except Exception as e:
                logger.warning(f"Failed to clear general chat messages: {str(e)}")
                # Don't fail the whole request if clearing fails
            
            return {
                "status": "success",
                "qualified": True,
                "migrated_messages": count,
                "case_created": str(case.id),
                "case_number": case_number
            }
        else:
            return {
                "status": "success",
                "qualified": False,
                "message": "User not qualified for case creation"
            }
        
    except Exception as e:
        logger.error(f"User migration error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to migrate user chat to case: {str(e)}"
        )

@router.get("/chat/summary/{thread_id}")
async def get_conversation_summary(
    thread_id: str,
    session: Session = Depends(get_db),
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    x_cookie_id: Optional[str] = Header(None, alias="X-Cookie-ID")
):
    """Get AI-generated summary of a conversation"""
    try:
        langgraph_service = LangGraphChatService(session)
        summary = await langgraph_service.get_conversation_summary(thread_id)
        
        return {
            "thread_id": thread_id,
            "summary": summary
        }
    except Exception as e:
        logger.error(f"Summary error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Could not generate summary: {str(e)}"
        )
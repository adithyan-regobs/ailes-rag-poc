from typing import List, Optional
from datetime import datetime
from uuid import UUID, uuid4
from pydantic import BaseModel
from sqlmodel import Session, select
from app.models.chat_message import ChatMessage
from app.models.user import User
from app.models.case import Case
from app.models.enums import UserRole
from app.core.encryption import encrypt_field, decrypt_field
import logging

logger = logging.getLogger(__name__)

class ChatMessageResponse(BaseModel):
    id: UUID
    chat_type: str
    case_id: Optional[UUID]
    user_id: Optional[UUID]
    thread_id: str
    role: str
    content: str
    created_at: datetime
    user_name: Optional[str] = None

class ChatHistoryResponse(BaseModel):
    messages: List[ChatMessageResponse]
    total_count: int
    thread_id: str

class ChatService:
    def __init__(self, session: Session):
        self.session = session

    async def save_general_chat_message(self, content: str, role: str, user_id: Optional[UUID] = None, user_role: Optional[str] = None, thread_id: Optional[str] = None, cookie_id: Optional[str] = None, session_id: Optional[str] = None, conversation_id: Optional[str] = None) -> ChatMessage:
        """Save a general chat message (landing page chat)"""
        if not thread_id:
            thread_id = f"user-{user_id}" if user_id else f"anon-{uuid4()}"
        
        message = ChatMessage(
            chat_type="general",
            case_id=None,
            user_id=user_id,
            user_role=user_role,
            thread_id=thread_id,
            cookie_id=cookie_id,
            session_id=session_id,
            role=role,
            content=await encrypt_field(content),
            conversation_id=conversation_id or thread_id,
            model_used="llama-3.2-1b",
            created_at=datetime.utcnow()
        )

        self.session.add(message)
        self.session.commit()
        self.session.refresh(message)

        logger.info(f"Saved general chat message: {message.id} for thread: {thread_id}")
        return message

    async def save_case_chat_message(
        self,
        content: str,
        role: str,
        case_id: UUID,
        user_id: Optional[UUID] = None,
        user_role: Optional[str] = None,
        session_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> ChatMessage:
        """Save a case-specific chat message"""
        case = self.session.get(Case, case_id)

        if not case:
            raise ValueError("Case not found")

        if user_role == UserRole.CLIENT.value and case.client_id != user_id:
            raise PermissionError("Client doesn't have access to this case")

        if user_role == UserRole.ADVISOR.value and case.advisor_id != user_id:
            raise PermissionError("Advisor not assigned to this case")

        # Generate role-based thread_id
        if user_role == UserRole.CLIENT.value:
            thread_id = f"case-{case_id}-client"
        elif user_role == UserRole.ADVISOR.value:
            thread_id = f"case-{case_id}-advisor"
        else:
            logger.error(f"Unknown user_role: '{user_role}' (type: {type(user_role)}) for case {case_id}. Expected: '{UserRole.CLIENT.value}' or '{UserRole.ADVISOR.value}'")
            raise ValueError(f"Invalid user role: {user_role}")

        message = ChatMessage(
            chat_type="case",
            case_id=case_id,
            user_id=user_id,
            user_role=user_role,
            thread_id=thread_id,
            session_id=session_id,
            role=role,
            content=await encrypt_field(content),
            conversation_id=conversation_id or thread_id,
            model_used="llama-3.2-1b",
            created_at=datetime.utcnow()
        )

        self.session.add(message)
        self.session.commit()
        self.session.refresh(message)

        logger.info(f"Saved case chat message: {message.id} for case: {case_id}")
        return message

    async def get_general_chat_history(
        self,
        thread_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> ChatHistoryResponse:
        """Get general chat history"""
        statement = select(ChatMessage).where(
            ChatMessage.chat_type == "general",
            ChatMessage.thread_id == thread_id
        ).order_by(ChatMessage.created_at.desc()).offset(offset).limit(limit)

        messages = self.session.exec(statement).all()

        count_statement = select(ChatMessage).where(
            ChatMessage.chat_type == "general",
            ChatMessage.thread_id == thread_id
        )
        total_count = len(self.session.exec(count_statement).all())

        message_responses = []
        for msg in messages:
            user_name = None
            if msg.user_id:
                user = self.session.get(User, msg.user_id)
                if user:
                    user_name = f"{user.first_name} {user.last_name}"

            message_responses.append(ChatMessageResponse(
                id=msg.id,
                chat_type=msg.chat_type,
                case_id=msg.case_id,
                user_id=msg.user_id,
                thread_id=msg.thread_id,
                role=msg.role,
                content=await decrypt_field(msg.content),
                created_at=msg.created_at,
                user_name=user_name
            ))
        
        return ChatHistoryResponse(
            messages=message_responses,
            total_count=total_count,
            thread_id=thread_id
        )
    
    async def get_case_chat_history(
        self,
        case_id: UUID,
        user_id: UUID,
        user_role: str,
        limit: int = 20,
        offset: int = 0,
    ) -> ChatHistoryResponse:
        """Get case-specific chat history based on user role"""
        case = self.session.get(Case, case_id)
        if not case:
            raise ValueError("Case not found")

        if user_role == UserRole.CLIENT.value and case.client_id != user_id:
            raise PermissionError("Client doesn't have access to this case")

        if user_role == UserRole.ADVISOR.value and case.advisor_id != user_id:
            raise PermissionError("Advisor not assigned to this case")


        # Generate role-based thread_id for client chat history
        if user_role == UserRole.CLIENT.value:
            thread_id = f"case-{case_id}-client"
        elif user_role == UserRole.ADVISOR.value:
            thread_id = f"case-{case_id}-advisor"
        else:
            logger.error(f"Unknown user_role in get_case_chat_history: '{user_role}' (type: {type(user_role)}) for case {case_id}. Expected: '{UserRole.CLIENT.value}' or '{UserRole.ADVISOR.value}'")
            raise ValueError(f"Invalid user role: {user_role}")

        statement = select(ChatMessage).where(
            ChatMessage.chat_type == "case",
            ChatMessage.case_id == case_id,
            ChatMessage.thread_id == thread_id
        ).order_by(ChatMessage.created_at.desc()).offset(offset).limit(limit)

        messages = self.session.exec(statement).all()

        count_statement = select(ChatMessage).where(
            ChatMessage.chat_type == "case",
            ChatMessage.case_id == case_id,
            ChatMessage.thread_id == thread_id
        )
        total_count = len(self.session.exec(count_statement).all())

        message_responses = []
        for msg in messages:
            user_name = None
            if msg.user_id:
                user = self.session.get(User, msg.user_id)
                if user:
                    user_name = f"{user.first_name} {user.last_name}"

            message_responses.append(ChatMessageResponse(
                id=msg.id,
                chat_type=msg.chat_type,
                case_id=msg.case_id,
                user_id=msg.user_id,
                thread_id=msg.thread_id,
                role=msg.role,
                content=await decrypt_field(msg.content),
                created_at=msg.created_at,
                user_name=user_name
            ))
        
        return ChatHistoryResponse(
            messages=message_responses,
            total_count=total_count,
            thread_id=thread_id
        )

    async def get_case_chat_with_context(
        self,
        case_id: UUID,
        user_id: UUID,
        user_role: str,
        include_general_context: bool = True,
        limit: int = 20,
        offset: int = 0,
    ) -> ChatHistoryResponse:
        """Get case-specific chat history (with general context)"""
        case = self.session.get(Case, case_id)
        if not case:
            raise ValueError("Case not found")

        if user_role == UserRole.CLIENT.value and case.client_id != user_id:
            raise PermissionError("Client doesn't have access to this case")

        if user_role == UserRole.ADVISOR.value and case.advisor_id != user_id:
            raise PermissionError("Advisor not assigned to this case")

        # Generate role-based thread_id
        if user_role == UserRole.CLIENT.value:
            thread_id = f"case-{case_id}-client"
        elif user_role == UserRole.ADVISOR.value:
            thread_id = f"case-{case_id}-advisor"
        else:
            logger.error(f"Unknown user_role in get_case_chat_with_context: '{user_role}' (type: {type(user_role)}) for case {case_id}. Expected: '{UserRole.CLIENT.value}' or '{UserRole.ADVISOR.value}'")
            raise ValueError(f"Invalid user role: {user_role}")

        if include_general_context:
            statement = select(ChatMessage).where(
                ChatMessage.case_id == case_id,
                ChatMessage.thread_id == thread_id,
                ChatMessage.chat_type.in_(["case", "case_context", "system"])
            ).order_by(ChatMessage.created_at.asc()).offset(offset).limit(limit)
        else:
            statement = select(ChatMessage).where(
                ChatMessage.case_id == case_id,
                ChatMessage.thread_id == thread_id,
                ChatMessage.chat_type == "case",
            ).order_by(ChatMessage.created_at.asc()).offset(offset).limit(limit)

        messages = self.session.exec(statement).all()

        message_responses = []
        for msg in messages:
            user_name = None
            if msg.user_id:
                user = self.session.get(User, msg.user_id)
                if user:
                    user_name = f"{user.first_name} {user.last_name}"
                
            elif msg.role == "system":
                user_name = "System"

            message_responses.append(ChatMessageResponse(
                id=msg.id,
                chat_type=msg.chat_type,
                case_id=msg.case_id,
                user_id=msg.user_id,
                thread_id=msg.thread_id,
                role=msg.role,
                content=await decrypt_field(msg.content),
                created_at=msg.created_at,
                user_name=user_name
            ))
        
        return ChatHistoryResponse(
            messages=message_responses,
            total_count=len(message_responses),
            thread_id=thread_id
        )

    async def migrate_anonymous_to_user(
        self,
        anonymous_thread_id: str,
        user_id: UUID,
        user_role: str,
    ) -> int:
        """Migrate anonymous chat to registered user - UPDATES TO USER THREAD_ID"""
        statement = select(ChatMessage).where(
            ChatMessage.thread_id == anonymous_thread_id,
            ChatMessage.chat_type == "general",
        )
        messages = self.session.exec(statement).all()
        
        # Generate proper user thread_id
        user_thread_id = f"user-{user_id}"
        
        count = 0

        for message in messages:
            message.user_id = user_id
            message.user_role = user_role
            message.thread_id = user_thread_id  # UPDATE TO USER THREAD_ID
            message.cookie_id = None
            count += 1

        self.session.commit()
        logger.info(f"Migrated {count} anonymous chat messages to user {user_id} - updated thread_id from {anonymous_thread_id} to {user_thread_id}")
        return count

    async def migrate_general_chat_to_case(
        self,
        user_id: UUID,
        case_id: UUID,
        user_role: str,
        include_general_chats: bool = True
    ) -> int:
        """Migrate user's general chat messages to case with proper role-based thread_id"""
        if not include_general_chats:
            return 0

        statement = select(ChatMessage).where(
            ChatMessage.user_id == user_id,
            ChatMessage.chat_type == "general",
        ).order_by(ChatMessage.created_at.asc())

        general_messages = self.session.exec(statement).all()

        if not general_messages:
            return 0

        # Generate proper case thread_id based on user role
        case_thread_id = f"case-{case_id}-{user_role.lower()}"

        bridge_message = ChatMessage(
            chat_type="system",
            case_id=case_id,
            user_id=None,
            user_role=None,
            thread_id=case_thread_id,
            role="system",
            content=await encrypt_field(f"--- Previous conversation from landing page ({len(general_messages)} messages) ---"),
            conversation_id=case_thread_id,
            model_used="system",
            created_at=general_messages[0].created_at
        )

        self.session.add(bridge_message)
        
        migrated_count = 0
        for msg in general_messages:
            case_message = ChatMessage( 
                chat_type="case_context",
                case_id=case_id,
                user_id=msg.user_id,
                user_role=user_role,  # Use provided user_role
                thread_id=case_thread_id,  # Use role-based thread_id
                cookie_id=None,
                session_id=msg.session_id,
                role=msg.role,
                content=msg.content,  # Keep content encrypted as-is
                conversation_id=case_thread_id,
                model_used=msg.model_used,
                created_at=msg.created_at,
                extra_metadata={"original_message_id": str(msg.id), "migrated_from": "general"}
            )
            self.session.add(case_message)
            migrated_count += 1

        self.session.commit()
        logger.info(f"Migrated {migrated_count} general chat messages to case {case_id} with thread_id {case_thread_id}")
        return migrated_count

    def create_anonymous_thread_id(self, cookie_id: Optional[str] = None) -> str:
        if cookie_id:
            return f"anon-{cookie_id}"
        return f"anon-{uuid4()}"

    async def get_user_general_chats(self, user_id: UUID) -> List[ChatMessage]:
        statement = select(ChatMessage).where(
            ChatMessage.user_id == user_id,
            ChatMessage.chat_type == "general"
        ).order_by(ChatMessage.created_at.asc())
        return self.session.exec(statement).all()

    async def migrate_anonymous_to_case(
        self,
        anonymous_thread_id: str,
        user_id: UUID,
        user_role: str,
        case_id: UUID
    ) -> int:
        """Migrate anonymous chat directly to case - UPDATES TO CASE THREAD_ID"""
        statement = select(ChatMessage).where(
            ChatMessage.thread_id == anonymous_thread_id,
            ChatMessage.chat_type == "general",
        )
        messages = self.session.exec(statement).all()
        
        if not messages:
            return 0
        
        # Generate proper case thread_id based on user role
        case_thread_id = f"case-{case_id}-{user_role.lower()}"
        
        count = 0
        for message in messages:
            # Update message to be case-related with proper case thread_id
            message.user_id = user_id
            message.user_role = user_role
            message.case_id = case_id
            message.chat_type = "case_context" 
            message.thread_id = case_thread_id  # UPDATE TO CASE THREAD_ID
            message.cookie_id = None
            count += 1

        self.session.commit()
        logger.info(f"Migrated {count} anonymous messages to case {case_id} - updated thread_id from {anonymous_thread_id} to {case_thread_id}")
        return count


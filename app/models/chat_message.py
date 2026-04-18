from sqlmodel import SQLModel, Field, Relationship, Column
from sqlalchemy import ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID as pgUUID, JSONB
from typing import Optional, TYPE_CHECKING, Dict, Any
from datetime import datetime
import uuid

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.case import Case

class ChatMessage(SQLModel, table=True):
    __tablename__ = "chat_messages"
    __table_args__ = (
        # Primary index for chat history retrieval
        Index('idx_chat_messages_thread_created', 'thread_id', 'created_at'),
        # Index for case-specific chats
        Index('idx_chat_messages_case_created', 'case_id', 'created_at'),
        # Index for user's chat history
        Index('idx_chat_messages_user_created', 'user_id', 'created_at'),
        # Index for anonymous sessions
        Index('idx_chat_messages_cookie_created', 'cookie_id', 'created_at'),
        # Composite index for chat type queries
        Index('idx_chat_messages_type_thread', 'chat_type', 'thread_id'),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False))
    chat_type: str = Field(max_length=50)  # "general" or "case"
    case_id: Optional[uuid.UUID] = Field(default=None, sa_column=Column(pgUUID(as_uuid=True), ForeignKey("cases.id"), nullable=True))
    user_id: Optional[uuid.UUID] = Field(default=None, sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=True))
    user_role: Optional[str] = Field(default=None, max_length=50)  # User's role at time of message
    thread_id: str = Field(max_length=255, index=True)
    cookie_id: Optional[str] = Field(default=None, max_length=255) 
    session_id: Optional[str] = Field(default=None, max_length=255)
    role: str = Field(max_length=50)  # "user" or "assistant"
    content: str = Field(min_length=1)  # The actual message
    conversation_id: Optional[str] = Field(default=None, max_length=255)
    model_used: Optional[str] = Field(default="llama-3.2-1b", max_length=100)
    tokens_used: Optional[int] = Field(default=None)
    extra_metadata: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSONB, nullable=True))
    summary_status: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)

    user: Optional["User"] = Relationship(back_populates="chat_messages")
    case: Optional["Case"] = Relationship(back_populates="chat_messages")
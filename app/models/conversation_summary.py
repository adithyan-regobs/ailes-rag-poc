from sqlmodel import SQLModel, Field, Column, Index
from sqlalchemy.dialects.postgresql import UUID as pgUUID
from typing import Optional
from datetime import datetime
import uuid

class ConversationSummary(SQLModel, table=True):
    __tablename__ = "conversation_summaries"
    __table_args__ = (
        Index('idx_summary_thread_updated', 'thread_id', 'last_updated'),
        Index('idx_summary_chat_type', 'chat_type'),
    )
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False))
    thread_id: str = Field(max_length=255, index=True)
    chat_type: str = Field(max_length=50)  # "general" or "case"
    summary_text: str = Field()
    total_messages: int = Field(default=0)  # Total messages when summary was created
    summarized_messages: int = Field(default=0) # How many messages are summarized
    last_updated: datetime = Field(default_factory=datetime.utcnow)
    created_at: datetime = Field(default_factory=datetime.utcnow)
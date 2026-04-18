from sqlmodel import SQLModel, Field, Relationship, Column
from sqlalchemy import ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID as pgUUID, JSONB
from typing import Optional, TYPE_CHECKING, Dict, Any, List
from datetime import datetime
from app.models.enums import UserRole
import uuid

if TYPE_CHECKING:
    from app.models.user import User  
    from app.models.case import Case


class CaseComment(SQLModel, table=True):
    __tablename__ = "case_comments"
    __table_args__ = (
        # Primary index for efficient chronological retrieval
        Index('idx_case_comments_case_created', 'case_id', 'created_at'),
        # Secondary index for user's comment history
        Index('idx_case_comments_sender_created', 'sender_id', 'created_at'),
        # Partial index for active comments only
        Index('idx_case_comments_active', 'case_id', postgresql_where=text('is_deleted = false')),
        # Index for reply threading
        Index('idx_case_comments_parent_id', 'parent_id'),
        # Composite index for threaded queries
        Index('idx_case_comments_case_parent', 'case_id', 'parent_id'),
    )

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    case_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("cases.id"), nullable=False, index=True)
    )
    sender_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    )
    message_content: str = Field(min_length=1, max_length=10000)
    sender_role: UserRole = Field(sa_column=Column(UserRole.get_sa_type(), nullable=False))
    parent_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("case_comments.id"), nullable=True)
    )
    attachment_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True)
    )
    is_edited: bool = Field(default=False)
    edited_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False, index=True)
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column_kwargs={"onupdate": datetime.utcnow}
    )
    is_deleted: bool = Field(default=False)

    # Relationships
    case: "Case" = Relationship(back_populates="comments")
    sender: "User" = Relationship(back_populates="sent_comments")
    
    parent: Optional["CaseComment"] = Relationship(
        back_populates="replies",
        sa_relationship_kwargs={
            "remote_side": "CaseComment.id",
            "cascade": "all, delete"
        }
    )
    replies: List["CaseComment"] = Relationship(
        back_populates="parent",
        sa_relationship_kwargs={
            "cascade": "all, delete"
        }
    )
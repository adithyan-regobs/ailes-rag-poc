from sqlmodel import SQLModel, Field, Relationship, Column
from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import UUID as pgUUID, JSONB
from typing import Optional, Dict, Any, TYPE_CHECKING
from datetime import datetime
import uuid
from app.models.enums import UserRole

if TYPE_CHECKING:
    from app.models.legalfirm import Legalfirm
    from app.models.advisor import Advisor
    from app.models.case import Case
    from app.models.case_comment import CaseComment
    from app.models.chat_message import ChatMessage


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    clerk_id: str = Field(index=True, unique=True, max_length=255)
    email: str = Field(unique=True, max_length=255)
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    role: UserRole = Field(sa_column=Column(UserRole.get_sa_type(), nullable=False))
    legalfirm_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("legalfirms.id"), nullable=True)
    )
    is_active: bool = Field(default=True)
    profile_data: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column_kwargs={"onupdate": datetime.utcnow}
    )

    legalfirm: Optional["Legalfirm"] = Relationship(back_populates="users")
    advisor_profile: Optional["Advisor"] = Relationship(
        back_populates="user",
        sa_relationship_kwargs={"uselist": False}
    )
    
    # Case relationships
    client_cases: list["Case"] = Relationship(
        back_populates="client",
        sa_relationship_kwargs={"foreign_keys": "Case.client_id"}
    )
    advisor_cases: list["Case"] = Relationship(
        back_populates="advisor", 
        sa_relationship_kwargs={"foreign_keys": "Case.advisor_id"}
    )
    
    # Comment relationships
    sent_comments: list["CaseComment"] = Relationship(back_populates="sender")

    # Chat relationships
    chat_messages: list["ChatMessage"] = Relationship(back_populates="user")
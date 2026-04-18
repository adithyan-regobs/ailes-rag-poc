from sqlmodel import SQLModel, Field, Relationship, Column
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as pgUUID
from typing import Optional, TYPE_CHECKING
from datetime import datetime
import uuid

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.case_comment import CaseComment
    from app.models.chat_message import ChatMessage
    from app.models.form_e import FormESubmission
    from app.models.legal_report import LegalReport


class Case(SQLModel, table=True):
    __tablename__ = "cases"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    case_number: str = Field(unique=True, max_length=20, index=True)  
    client_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    )
    advisor_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    )
    status: str = Field(default="pending_advisor", max_length=50)  # pending_advisor, active, completed
    case_type: str = Field(default="divorce", max_length=100)  # divorce, custody, property, etc.
    title: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column_kwargs={"onupdate": datetime.utcnow}
    )

    # Relationships
    client: "User" = Relationship(
        back_populates="client_cases",
        sa_relationship_kwargs={
            "foreign_keys": "[Case.client_id]",
            "uselist": False
        }
    )
    advisor: Optional["User"] = Relationship(
        back_populates="advisor_cases", 
        sa_relationship_kwargs={
            "foreign_keys": "[Case.advisor_id]",
            "uselist": False
        }
    )
    comments: list["CaseComment"] = Relationship(back_populates="case")
    chat_messages: list["ChatMessage"] = Relationship(back_populates="case")
    form_e_submission: Optional["FormESubmission"] = Relationship(
        back_populates="case",
        sa_relationship_kwargs={"uselist": False}
    )
    legal_reports: list["LegalReport"] = Relationship(back_populates="case")

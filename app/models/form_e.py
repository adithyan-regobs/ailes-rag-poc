from sqlmodel import SQLModel, Field, Column, Relationship
from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import UUID as pgUUID, JSONB
from typing import Optional, Dict, Any, List, TYPE_CHECKING
from datetime import datetime
import uuid
from app.core.encryption.encrypted_jsonb_type import EncryptedJSONB, EncryptedJSONBNullable

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.user import User


class FormESubmission(SQLModel, table=True):
    __tablename__ = "form_e_submissions"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    case_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    )
    user_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    )
    
    # Form data stored as encrypted JSONB following industry standards
    general_information: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(EncryptedJSONB, nullable=False)
    )
    financial_details: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(EncryptedJSONB, nullable=False)
    )
    other_information: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(EncryptedJSONB, nullable=False)
    )
    sought_outcome: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(EncryptedJSONB, nullable=False)
    )
    
    # Timestamps
    submitted_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)

    # Relationships
    case: Optional["Case"] = Relationship(back_populates="form_e_submission")
    user: Optional["User"] = Relationship()
    history: List["FormEHistory"] = Relationship(back_populates="form_e")


class FormEHistory(SQLModel, table=True):
    __tablename__ = "form_e_history"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    form_e_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("form_e_submissions.id", ondelete="CASCADE"), nullable=False)
    )
    version: int = Field(nullable=False)
    user_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    )
    
    # Snapshot of previous version (encrypted)
    general_information: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(EncryptedJSONBNullable, nullable=True)
    )
    financial_details: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(EncryptedJSONBNullable, nullable=True)
    )
    other_information: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(EncryptedJSONBNullable, nullable=True)
    )
    sought_outcome: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(EncryptedJSONBNullable, nullable=True)
    )
    
    submitted_at: Optional[datetime] = None
    
    # Relationships
    form_e: Optional["FormESubmission"] = Relationship(back_populates="history")
    user: Optional["User"] = Relationship()
from sqlmodel import SQLModel, Field, Column, Relationship
from sqlalchemy import ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID as pgUUID, ARRAY
from sqlalchemy import Text, Boolean
from typing import Optional, Dict, Any, List, TYPE_CHECKING
from datetime import datetime
import uuid
from app.core.encryption.encrypted_jsonb_type import EncryptedJSONBNullable

if TYPE_CHECKING:
    from app.models.case import Case
    from app.models.user import User


class LegalReport(SQLModel, table=True):
    __tablename__ = "legal_reports"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    case_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    )
    created_by_user_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    )
    
    # Report Content
    judgment_report: str = Field(sa_column=Column(Text, nullable=False))
    explanatory_report: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    
    # Data Sources Used (for reference/debugging)
    chat_summary_used: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    form_e_data_used: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(EncryptedJSONBNullable, nullable=True)
    )
    legal_laws_used: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    
    # Version Control
    version: int = Field(default=1, nullable=False)
    is_current: bool = Field(default=True, nullable=False)
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column_kwargs={"onupdate": datetime.utcnow}
    )
    
    # Status
    status: str = Field(default="active", max_length=50)  # active, archived
    
    # Relationships
    case: Optional["Case"] = Relationship(back_populates="legal_reports")
    created_by: Optional["User"] = Relationship()
    history: List["LegalReportHistory"] = Relationship(back_populates="report")


class LegalReportHistory(SQLModel, table=True):
    __tablename__ = "legal_reports_history"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    report_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("legal_reports.id", ondelete="CASCADE"), nullable=False)
    )
    version: int = Field(nullable=False)
    
    # Historical Content
    judgment_report: str = Field(sa_column=Column(Text, nullable=False))
    explanatory_report: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    
    # Change Metadata
    changed_by_user_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    )
    change_description: Optional[str] = Field(default=None)
    changed_fields: Optional[List[str]] = Field(
        default=None,
        sa_column=Column(ARRAY(Text), nullable=True)
    )
    
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    
    # Relationships
    report: Optional["LegalReport"] = Relationship(back_populates="history")
    changed_by: Optional["User"] = Relationship()


# Define indexes (SQLModel doesn't handle complex indexes well, so we define them manually)
__all__ = ["LegalReport", "LegalReportHistory"]
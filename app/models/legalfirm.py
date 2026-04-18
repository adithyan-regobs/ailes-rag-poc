from sqlmodel import SQLModel, Field, Relationship, Column
from sqlalchemy.dialects.postgresql import UUID as pgUUID
from typing import Optional, List, TYPE_CHECKING
from datetime import datetime
import uuid

if TYPE_CHECKING:
    from app.models.user import User


class Legalfirm(SQLModel, table=True):
    __tablename__ = "legalfirms"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True, nullable=False)
    )
    name: str = Field(unique=True, max_length=255)
    domain: Optional[str] = Field(default=None, unique=True, max_length=255)
    status: str = Field(default="active", max_length=50)
    contact_email: Optional[str] = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column_kwargs={"onupdate": datetime.utcnow}
    )

    users: List["User"] = Relationship(back_populates="legalfirm")
    

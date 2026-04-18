from sqlmodel import SQLModel, Field, Relationship, Column
from sqlalchemy import Numeric, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as pgUUID
from typing import Optional, TYPE_CHECKING
from datetime import datetime
import uuid
from decimal import Decimal

if TYPE_CHECKING:
    from app.models.user import User


class Advisor(SQLModel, table=True):
    __tablename__ = "advisors"

    id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), ForeignKey("users.id"), primary_key=True, nullable=False)
    )
    specialization: Optional[str] = Field(default=None, max_length=255)
    bio: Optional[str] = Field(default=None)
    website: Optional[str] = Field(default=None, max_length=255)
    sra_number: str = Field(unique=True, max_length=100)
    status: str = Field(default="available", max_length=50)
    is_verified: bool = Field(default=False)
    avg_rating: Optional[Decimal] = Field(
        default=Decimal('5.0'),
        sa_column=Column(Numeric(2, 1), nullable=True)
    )
    total_reviews: int = Field(default=100)
    created_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column_kwargs={"onupdate": datetime.utcnow}
    )

    user: "User" = Relationship(back_populates="advisor_profile")

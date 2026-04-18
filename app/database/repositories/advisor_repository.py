from sqlmodel import Session, select, func
from sqlalchemy.orm import selectinload
from typing import List, Optional
from datetime import datetime
from app.models.advisor import Advisor
from app.models.user import User
from pydantic import UUID4

class AdvisorRepository:
    def __init__(self, session: Session):
        self.session = session

    def count_all(self) -> int:
        return self.session.exec(select(func.count(Advisor.id))).one()

    def count_verified(self) -> int:
        return self.session.exec(
            select(func.count(Advisor.id)).where(Advisor.is_verified == True)
        ).one()

    def count_unverified(self) -> int:
        return self.session.exec(
            select(func.count(Advisor.id)).where(Advisor.is_verified == False)
        ).one()

    def get_by_id(self, advisor_id: UUID4) -> Optional[Advisor]:
        return self.session.exec(
            select(Advisor)
            .options(selectinload(Advisor.user).selectinload(User.legalfirm))
            .where(Advisor.id == advisor_id)
        ).first()

    def get_advisors_with_filters(
        self,
        is_verified: Optional[bool] = None,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Advisor]:
        query = select(Advisor).options(
            selectinload(Advisor.user).selectinload(User.legalfirm)
        )

        if is_verified is not None:
            query = query.where(Advisor.is_verified == is_verified)

        if status:
            query = query.where(Advisor.status == status)

        query = query.order_by(Advisor.created_at.desc()).limit(limit).offset(offset)

        return self.session.exec(query).all()

    def update_advisor(self, advisor: Advisor) -> Advisor:
        advisor.updated_at = datetime.utcnow()
        self.session.add(advisor)
        self.session.commit()
        self.session.refresh(advisor)
        return advisor
    
    def get_verified_advisors(self, specialization: Optional[str] = None, status: str = "available", limit: int = 50, offset: int = 0) -> List[Advisor]:
        """Get list of verified advisors with filters"""
        
        # Build query with eager loading to prevent N+1 queries
        statement = select(Advisor).options(selectinload(Advisor.user).selectinload(User.legalfirm)).join(User).where(
            Advisor.id == User.id,
            Advisor.status == status,
            Advisor.is_verified == True,
            User.is_active == True
        )

        # Apply specialization filter if provided
        if specialization:
            statement = statement.where(Advisor.specialization.ilike(f"%{specialization}%"))
            
        statement = statement.order_by(Advisor.avg_rating.desc(), Advisor.total_reviews.desc())
        statement = statement.offset(offset).limit(limit)

        return self.session.exec(statement).all()
    
    def get_verified_advisor_by_id(self, advisor_id: str) -> Optional[Advisor]:
        """Get a single verified advisor by ID"""
        statement = select(Advisor).options(selectinload(Advisor.user).selectinload(User.legalfirm)).join(User).where(
            Advisor.id == advisor_id,
            Advisor.is_verified == True,
        )

        return self.session.exec(statement).first()

    def get_advisor_by_user_id(self, user_id: UUID4) -> Optional[Advisor]:
        """Get advisor by user ID (for profile completion)"""
        return self.session.exec(
            select(Advisor)
            .options(selectinload(Advisor.user).selectinload(User.legalfirm))
            .where(Advisor.id == user_id)
        ).first()

    def get_by_sra_number(self, sra_number: str, exclude_user_id: Optional[UUID4] = None) -> Optional[Advisor]:
        """Check if SRA number already exists"""
        query = select(Advisor).where(Advisor.sra_number == sra_number)
        if exclude_user_id:
            query = query.where(Advisor.id != exclude_user_id)
        return self.session.exec(query).first()

    def create_advisor_profile(self, user_id: UUID4, sra_number: str) -> Advisor:
        """Create advisor profile for existing user"""
        new_advisor = Advisor(
            id=user_id,
            sra_number=sra_number,
            status="available",
            is_verified=False
        )
        self.session.add(new_advisor)
        self.session.commit()
        self.session.refresh(new_advisor)
        return new_advisor

    def update_advisor_profile(self, advisor: Advisor, **kwargs) -> Advisor:
        """Update advisor profile with provided fields"""
        for field, value in kwargs.items():
            if hasattr(advisor, field) and value is not None:
                setattr(advisor, field, value)
        
        advisor.updated_at = datetime.utcnow()
        self.session.add(advisor)
        self.session.commit()
        self.session.refresh(advisor)
        return advisor
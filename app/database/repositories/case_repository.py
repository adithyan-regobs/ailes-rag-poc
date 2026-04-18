from sqlmodel import Session, select, func
from typing import List, Optional
from app.models.case import Case
from app.models.user import User
from app.models.enums import UserRole
from pydantic import UUID4
import sqlalchemy as sa
import logging

logger = logging.getLogger(__name__)

class CaseRepository:
    def __init__(self, session: Session):
        self.session = session
        
    def get_cases_by_client_id(self, client_id: UUID4) -> List[Case]:
        """Get all cases for a specific client"""
        return self.session.exec(
            select(Case).where(Case.client_id == client_id)
            .order_by(Case.created_at.desc())
        ).all()
        
    def get_cases_by_advisor_id(self, advisor_id: UUID4) -> List[Case]:
        """Get all cases assigned to a specific advisor"""
        return self.session.exec(
            select(Case).where(Case.advisor_id == advisor_id)
            .order_by(Case.created_at.desc())
        ).all()
        
    def get_all_cases(self) -> List[Case]:
        """Get all cases (admin view)"""
        return self.session.exec(
            select(Case).order_by(Case.created_at.desc())
        ).all()
        
    def get_case_by_id(self, case_id: UUID4) -> Optional[Case]:
        """Get a specific case by ID"""
        return self.session.get(Case, case_id)
    
    def get_user_by_id(self, user_id: UUID4) -> Optional[User]:
        """Get user by ID"""
        return self.session.get(User, user_id)
    
    def get_last_case_globally(self) -> Optional[Case]:
        """Get the last case created globally (for global case numbering)"""
        return self.session.exec(
            select(Case)
            .order_by(Case.created_at.desc())
            .limit(1)
        ).first()
        
    def create_case(self, case: Case) -> Case:
        """Create a new case"""
        try:
            self.session.add(case)
            self.session.commit()
            self.session.refresh(case)
            logger.info(f"Created case {case.case_number} for client {case.client_id}")
            return case
        except Exception as e:
            self.session.rollback()
            logger.error(f"Failed to create case: {str(e)}")
            raise
    
    def update_case(self, case: Case) -> Case:
        """Update an existing case"""
        self.session.add(case)
        self.session.commit()
        self.session.refresh(case)
        logger.info(f"Updated case {case.case_number}")
        return case
    
    def has_access_to_case(self, case: Case, user: User) -> bool:
        """Check if user has access to the case based on role"""
        if user.role == UserRole.ADMIN:
            return True
        elif user.role == UserRole.CLIENT and case.client_id == user.id:
            return True
        elif user.role == UserRole.ADVISOR and case.advisor_id == user.id:
            return True
        return False
    
    def get_next_case_number(self) -> str:
        """Get the next case number using database sequence (thread-safe)"""
        result = self.session.execute(sa.text("SELECT nextval('case_number_seq')"))
        next_number = result.scalar()
        return f"Case #{next_number}"
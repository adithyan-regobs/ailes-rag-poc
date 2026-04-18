from sqlmodel import Session, select, func
from sqlalchemy.orm import selectinload
from typing import List, Optional
from datetime import datetime, timedelta
from app.models.user import User
from app.models.advisor import Advisor
from app.models.legalfirm import Legalfirm
from app.models.enums import UserRole
from pydantic import UUID4

class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def count_all(self) -> int:
        return self.session.exec(select(func.count(User.id))).one()

    def count_by_role(self, role: UserRole) -> int:
        return self.session.exec(
            select(func.count(User.id)).where(User.role == role)
        ).one()

    def count_active(self) -> int:
        return self.session.exec(
            select(func.count(User.id)).where(User.is_active == True)
        ).one()

    def count_inactive(self) -> int:
        return self.session.exec(
            select(func.count(User.id)).where(User.is_active == False)
        ).one()

    def count_recent(self, days: int = 7) -> int:
        since_date = datetime.utcnow() - timedelta(days=days)
        return self.session.exec(
            select(func.count(User.id)).where(User.created_at >= since_date)
        ).one()

    def get_by_id(self, user_id: UUID4, include_advisor_profile: bool = False) -> Optional[User]:
        if include_advisor_profile:
            return self.session.exec(
                select(User)
                .options(selectinload(User.advisor_profile), selectinload(User.legalfirm))
                .where(User.id == user_id)
            ).first()
        return self.session.get(User, user_id)

    def get_users_with_filters(
        self,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
        include_advisor_profile: bool = False
    ) -> List[User]:
        query = select(User)

        if include_advisor_profile or role == UserRole.ADVISOR:
            query = query.options(selectinload(User.advisor_profile))
            query = query.join(Advisor, User.id == Advisor.id, isouter=True)

        if role:
            query = query.where(User.role == role)

        if is_active is not None:
            query = query.where(User.is_active == is_active)

        query = query.order_by(User.created_at.desc()).limit(limit).offset(offset)

        return self.session.exec(query).all()

    def update_user(self, user: User) -> User:
        user.updated_at = datetime.utcnow()
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user
    
    def get_user_by_clerk_id(self, clerk_id: str) -> Optional[User]:
        """Get user by clerk ID with optimized query"""
        statement = select(User).where(User.clerk_id == clerk_id)
        return self.session.exec(statement).first()
    
    def get_user_by_clerk_id_optimized(self, clerk_id: str) -> Optional[dict]:
        """Get user by clerk ID with optimized query returning only needed fields"""
        statement = select(
            User.id,
            User.clerk_id,
            User.email,
            User.first_name,
            User.last_name,
            User.role,
            User.is_active
        ).where(User.clerk_id == clerk_id)
        result = self.session.exec(statement).first()
        
        if result:
            return {
                'id':result[0],
                'clerk_id' : result[1],
                'email' : result[2],
                'first_name' : result[3],
                'last_name' : result[4],
                'role' : result[5],
                'is_active' : result[6]
            }
        return None
    
    def get_user_with_advisor_profile(self, clerk_id: str) -> Optional[User]:
        """Get user with advisor profile and legal firm eagerly loaded"""
        statement = select(User).options( 
                                        selectinload(User.advisor_profile),
                                        selectinload(User.legalfirm)
        ).where(User.clerk_id == clerk_id)
        return self.session.exec(statement).first()
    
    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        statement = select(User).where(User.email == email)
        return self.session.exec(statement).first()
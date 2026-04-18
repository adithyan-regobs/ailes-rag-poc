from typing import Optional
from sqlmodel import Session, select
from app.models.user import User
from app.models.enums import UserRole
from app.core.errors import raise_api_error,ErrorCode
from fastapi import HTTPException
import logging
from app.models.advisor import Advisor
from app.models.legalfirm import Legalfirm

logger = logging.getLogger(__name__)

class WebhookRepository:
    def create_user(self, clerk_id: str, email: str, first_name: str, last_name: str, role: UserRole, db: Session,
                    sra_number: Optional[str] = None,
                    is_verified: bool = False,
                    specialization: Optional[str] = None,
                    bio: Optional[str] = None,
                    website: Optional[str] = None,
                    firm_name: Optional[str] = None,
                    firm_domain: Optional[str] = None,
                    firm_contact_email: Optional[str] = None) -> User:
        """Create a new user in the database"""
        try:
            new_user = User(clerk_id=clerk_id, email=email, first_name=first_name, last_name=last_name, role=role, legalfirm_id=None, is_active=True, profile_data={})
            db.add(new_user)
            db.commit()
            db.refresh(new_user)

            if role == UserRole.ADVISOR and sra_number:
                advisor_profile = Advisor(
                    id=new_user.id,
                    sra_number=sra_number,
                    is_verified=is_verified,
                    specialization=specialization,
                    bio=bio,
                    website=website
                )
                db.add(advisor_profile)
                db.commit()
                db.refresh(advisor_profile)

            if role == UserRole.ADVISOR and firm_name:
                # Check if legalfirm with this name already exists or create a new one
                legalfirm = db.exec(select(Legalfirm).where(Legalfirm.name == firm_name)).first()
                if not legalfirm:
                    legalfirm = Legalfirm(
                        name=firm_name,
                        domain=firm_domain,
                        contact_email=firm_contact_email
                    )
                    db.add(legalfirm)
                    db.commit()
                    db.refresh(legalfirm)
                new_user.legalfirm_id = legalfirm.id
                db.add(new_user)
                db.commit()
                db.refresh(new_user)

            return new_user

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Database error during user creation: {str(e)}")
            db.rollback()
            raise_api_error(ErrorCode.DATABASE_ERROR, {"user_id": clerk_id, "error": str(e)})
            raise  # Re-raise the error instead of returning None
            
    def update_user( self, user: User, first_name: Optional[str], last_name: Optional[str], email: Optional[str], db: Session) -> User:
        """Update a user's information"""
        try:
            if first_name:
                user.first_name = first_name
            if last_name:
                user.last_name = last_name
            if email:
                user.email = email
                
            db.commit()
            db.refresh(user)
            
            return user
        
        except Exception as e:
            logger.error(f"Database error during user update: {str(e)}")
            db.rollback()
            raise_api_error(ErrorCode.DATABASE_ERROR, {"user_id": user.clerk_id, "error": str(e)})
            raise  # Re-raise the error instead of returning None
            
    def soft_delete_user(self, user: User, db: Session) -> None:
        """Soft delete a user by setting is_active to False"""
        try:
            user.is_active = False
            db.commit()
            
        except Exception as e:
            logger.error(f"Database error during user deletion: {str(e)}")
            db.rollback()
            raise_api_error(ErrorCode.DATABASE_ERROR, {"user_id": user.clerk_id,"error": str(e)})
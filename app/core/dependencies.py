from fastapi import Depends, Header
from sqlmodel import Session, select
from typing import Optional
from app.database.session import get_db
from app.models.user import User
from app.models.enums import UserRole
from app.core.errors import raise_api_error, ErrorCode
import logging

logger = logging.getLogger(__name__)


async def get_current_user(
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    session: Session = Depends(get_db)
) -> User:
    """Get current user from headers - validates user exists"""
    if not x_user_id:
        raise_api_error(ErrorCode.MISSING_TOKEN)
    
    statement = select(User).where(User.clerk_id == x_user_id)
    user = session.exec(statement).first()
    
    if not user:
        logger.warning(f"User not found in database: {x_user_id}")
        raise_api_error(ErrorCode.USER_NOT_FOUND)
    
    if not user.is_active:
        logger.warning(f"Inactive user attempted access: {x_user_id}")
        raise_api_error(ErrorCode.ACCOUNT_DEACTIVATED)
    
    return user


async def require_admin(
    current_user: User = Depends(get_current_user)
) -> User:
    """Require user to have admin role"""
    if current_user.role != UserRole.ADMIN:
        logger.warning(f"Non-admin user attempted admin access: {current_user.clerk_id} (role: {current_user.role.value})")
        raise_api_error(ErrorCode.ROLE_MISMATCH, {
            "expected_role": "admin",
            "actual_role": current_user.role.value
        })
    
    return current_user


async def require_advisor(
    current_user: User = Depends(get_current_user)
) -> User:
    """Require user to have advisor role"""
    if current_user.role != UserRole.ADVISOR:
        logger.warning(f"Non-advisor user attempted advisor access: {current_user.clerk_id} (role: {current_user.role.value})")
        raise_api_error(ErrorCode.ROLE_MISMATCH, {
            "expected_role": "advisor",
            "actual_role": current_user.role.value
        })
    
    return current_user


async def require_client(
    current_user: User = Depends(get_current_user)
) -> User:
    """Require user to have client role"""
    if current_user.role != UserRole.CLIENT:
        logger.warning(f"Non-client user attempted client access: {current_user.clerk_id} (role: {current_user.role.value})")
        raise_api_error(ErrorCode.ROLE_MISMATCH, {
            "expected_role": "client",
            "actual_role": current_user.role.value
        })
    
    return current_user
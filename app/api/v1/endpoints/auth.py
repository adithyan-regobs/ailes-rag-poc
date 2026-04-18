from fastapi import APIRouter, Depends, Header
from sqlmodel import Session
from app.database.session import get_db
from app.core.services.auth_service import AuthService, LoginResponse
from app.database.repositories.user_repository import UserRepository
import logging
import time

router = APIRouter()
logger = logging.getLogger(__name__)

def get_auth_service(session: Session = Depends(get_db)) -> AuthService:
    """Dependency to create AuthService with repository"""
    user_repo = UserRepository(session)
    return AuthService(user_repo)

@router.post("/client/login", response_model=LoginResponse)
async def client_login(
    clerk_id: str = Header(..., alias="X-User-ID"),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Client login endpoint"""
    start_time = time.time()
    logger.info(f"[TIMING] Client login START - Clerk ID: {clerk_id}")
    
    try:
        response, _ = auth_service.client_login(clerk_id)
        
        end_time = time.time()
        total_duration = (end_time - start_time) * 1000
        logger.info(f"[TIMING] Client login TOTAL duration: {total_duration:.2f}ms")
        
        return response
    except Exception as e:
        end_time = time.time()
        total_duration = (end_time - start_time) * 1000
        logger.error(f"[TIMING] Client login FAILED after {total_duration:.2f}ms: {str(e)}")
        raise

@router.post("/advisor/login", response_model=LoginResponse)
async def advisor_login(
    clerk_id: str = Header(..., alias="X-User-ID"),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Advisor login endpoint"""
    start_time = time.time()
    logger.info(f"[TIMING] Advisor login START - Clerk ID: {clerk_id}")
    
    try:
        response, _ = auth_service.advisor_login(clerk_id)
        
        end_time = time.time()
        total_duration = (end_time - start_time) * 1000
        logger.info(f"[TIMING] Advisor login TOTAL duration: {total_duration:.2f}ms")
        
        return response
    except Exception as e:
        end_time = time.time()
        total_duration = (end_time - start_time) * 1000
        logger.error(f"[TIMING] Advisor login FAILED after {total_duration:.2f}ms: {str(e)}")
        raise

@router.post("/admin/login", response_model=LoginResponse)
async def admin_login(
    clerk_id: str = Header(..., alias="X-User-ID"),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Admin login endpoint"""
    start_time = time.time()
    logger.info(f"[TIMING] Admin login START - Clerk ID: {clerk_id}")
    
    try:
        response, _ = auth_service.admin_login(clerk_id)
        
        end_time = time.time()
        total_duration = (end_time - start_time) * 1000
        logger.info(f"[TIMING] Admin login TOTAL duration: {total_duration:.2f}ms")
        
        return response
    except Exception as e:
        end_time = time.time()
        total_duration = (end_time - start_time) * 1000
        logger.error(f"[TIMING] Admin login FAILED after {total_duration:.2f}ms: {str(e)}")
        raise
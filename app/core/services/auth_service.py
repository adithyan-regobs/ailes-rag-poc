import time
from typing import Optional, Tuple
from pydantic import BaseModel
from app.models.user import User
from app.models.enums import UserRole
from app.core.errors import raise_api_error, ErrorCode
from app.database.repositories.user_repository import UserRepository
import logging

logger = logging.getLogger(__name__)

# Request/Response Models
class LoginResponse(BaseModel):
    id: str
    email: str
    first_name: str
    last_name: str
    role: str
    is_verified: Optional[bool] = None
    
class AuthService:
    def __init__(self, user_repository: UserRepository):
        self.user_repository = user_repository
        
    def client_login(self, clerk_id: str) -> Tuple[LoginResponse, dict]:
        """Handle client login with timing metrics"""
        timing_data = {}
        if not clerk_id:
            raise_api_error(ErrorCode.MISSING_TOKEN)
            
        db_start_time = time.time()
        logger.info("[TIMING] Database query START")
        
        user_data = self.user_repository.get_user_by_clerk_id_optimized(clerk_id)
        
        db_end_time = time.time()
        db_duration = (db_end_time - db_start_time) * 1000
        logger.info(f"[TIMING] Database query COMPLETED in {db_duration:.2f}ms")
        timing_data['db_duration'] = db_duration
        
        if not user_data:
            logger.warning(f"User not found in database: {clerk_id}")
            raise_api_error(ErrorCode.USER_NOT_FOUND)
            
        role_start_time = time.time()
        logger.info("[TIMING] Role validation START")
        
        if user_data['role'].value != "client":
            logger.warning(f"Role mismatch for user {clerk_id}: expected client, got {user_data['role'].value}")
            raise_api_error(ErrorCode.ROLE_MISMATCH, {
                "expected_role": "client",
                "actual_role": user_data['role'].value
            })
            
        if not user_data['is_active']:
            logger.warning(f"Inactive user attempted login: {clerk_id}")
            raise_api_error(ErrorCode.ACCOUNT_DEACTIVATED)
            
        role_end_time = time.time()
        role_duration = (role_end_time - role_start_time) * 1000
        logger.info(f"[TIMING] Role validation COMPLETED in {role_duration:.2f}ms")
        timing_data['role_duration'] = role_duration
        
        response_start_time = time.time()
        logger.info("[TIMING] Response building START")
        
        response = LoginResponse(
            id=str(user_data['id']),
            email=user_data['email'],
            first_name=user_data['first_name'],
            last_name=user_data['last_name'],
            role=user_data['role'].value
        )
        
        response_end_time = time.time()
        response_duration = (response_end_time - response_start_time) * 1000
        logger.info(f"[TIMING] Response building COMPLETED in {response_duration:.2f}ms")
        timing_data['response_duration'] = response_duration

        logger.info(f"[TIMING] User login successful: {user_data['email']} (role: {user_data['role'].value})")

        return response, timing_data
    
    def advisor_login(self, clerk_id: str) -> Tuple[LoginResponse, dict]:
        """Handle advisor login with timing metrics"""
        timing_data = {}
        
        if not clerk_id:
            raise_api_error(ErrorCode.MISSING_TOKEN)
            
        # Database query timing
        db_start_time = time.time()
        logger.info("[TIMING] Database query START")
        
        # Get user with advisor profile
        user = self.user_repository.get_user_with_advisor_profile(clerk_id)
        db_end_time = time.time()
        db_duration = (db_end_time - db_start_time) * 1000
        logger.info(f"[TIMING] Database query COMPLETED in {db_duration:.2f}ms")
        timing_data['db_duration'] = db_duration
        
        if not user:
            logger.warning(f"User not found in database: {clerk_id}")
            raise_api_error(ErrorCode.USER_NOT_FOUND)
            
        # Role validation timing
        role_start_time = time.time()
        logger.info("[TIMING] Role validation START")
        
        if user.role.value != "advisor":
            logger.warning(f"Role mismatch for user {clerk_id}: expected advisor, got {user.role.value}")
            raise_api_error(ErrorCode.ROLE_MISMATCH, {
                "expected_role": "advisor",
                "actual_role": user.role.value
            })
            
        if not user.is_active:
            logger.warning(f"Inactive user attempted login: {clerk_id}")
            raise_api_error(ErrorCode.ACCOUNT_DEACTIVATED)
            
        role_end_time = time.time()
        role_duration = (role_end_time - role_start_time) * 1000
        logger.info(f"[TIMING] Role validation COMPLETED in {role_duration:.2f}ms")
        timing_data['role_duration'] = role_duration
        
        # Response building timing
        response_start_time = time.time()
        logger.info("[TIMING] Response building START")
        
        # Get verification status
        is_verified = False
        if user.advisor_profile:
            is_verified = user.advisor_profile.is_verified
            
        response = LoginResponse(
            id=str(user.id),
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            role=user.role.value,
            is_verified=is_verified
        )
        
        response_end_time = time.time()
        response_duration = (response_end_time - response_start_time) * 1000
        logger.info(f"[TIMING] Response building COMPLETED in {response_duration:.2f}ms")
        timing_data['response_duration'] = response_duration

        logger.info(f"[TIMING] User login successful: {user.email} (role: {user.role.value})")

        return response, timing_data
    
    def admin_login(self, clerk_id: str) -> Tuple[LoginResponse, dict]:
        """Handle admin login with timing metrics"""
        timing_data = {}
        
        if not clerk_id:
            raise_api_error(ErrorCode.MISSING_TOKEN)
            
        # Database query timing
        db_start_time = time.time()
        logger.info("[TIMING] Database query START")
        
        # Get optimized user data
        user_data = self.user_repository.get_user_by_clerk_id_optimized(clerk_id)
        
        db_end_time = time.time()
        db_duration = (db_end_time - db_start_time) * 1000
        logger.info(f"[TIMING] Database query COMPLETED in {db_duration:.2f}ms")
        timing_data['db_duration'] = db_duration
        
        if not user_data:
            logger.warning(f"User not found in database: {clerk_id}")
            raise_api_error(ErrorCode.USER_NOT_FOUND)
            
        # Role validation timing
        role_start_time = time.time()
        logger.info("[TIMING] Role validation START")
        
        if user_data['role'] != UserRole.ADMIN:
            logger.warning(f"Role mismatch for user {clerk_id}: expected admin, got {user_data['role'].value}")
            raise_api_error(ErrorCode.ROLE_MISMATCH, {
                "expected_role": "admin",
                "actual_role": user_data['role'].value
            })
            
        if not user_data['is_active']:
            logger.warning(f"Inactive user attempted login: {clerk_id}")
            raise_api_error(ErrorCode.ACCOUNT_DEACTIVATED)
            
        role_end_time = time.time()
        role_duration = (role_end_time - role_start_time) * 1000
        logger.info(f"[TIMING] Role validation COMPLETED in {role_duration:.2f}ms")
        timing_data['role_duration'] = role_duration
        
        # Response building timing
        response_start_time = time.time()
        logger.info("[TIMING] Response building START")
        
        response = LoginResponse(
            id=str(user_data['id']),
            email=user_data['email'],
            first_name=user_data['first_name'],
            last_name=user_data['last_name'],
            role=user_data['role'].value
        )
        
        response_end_time = time.time()
        response_duration = (response_end_time - response_start_time) * 1000
        logger.info(f"[TIMING] Response building COMPLETED in {response_duration:.2f}ms")
        timing_data['response_duration'] = response_duration
        
        logger.info(f"[TIMING] Admin login successful: {user_data['email']} (role: {user_data['role'].value})")
        
        return response, timing_data
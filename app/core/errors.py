from enum import Enum
from typing import Optional, Dict, Any
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

class ErrorCode(Enum):
    # Authentication & Authorization (1xx)
    MISSING_TOKEN = "101"
    INVALID_TOKEN = "102"
    ROLE_MISMATCH = "103"
    INVALID_SIGNATURE = "104"
    INVALID_AZP = "105"
    UNSAFE_ROLE = "106"  # User role stuck in unsafe_metadata
    USER_NOT_FOUND = "107"
    ACCOUNT_DEACTIVATED = "108"
    INVALID_WEBHOOK = "109"
    AUTH_SERVICE_UNAVAILABLE = "110"
    ROLE_TEMPLATE_SYNTAX = "111"  # Role contains {{role}} template syntax
    NO_ROLE_FOUND = "112"  # No role in any metadata field
    
    # Validation (2xx)
    INVALID_EMAIL = "201"
    INVALID_PASSWORD = "202"
    PASSWORD_MISMATCH = "203"
    MISSING_FIRST_NAME = "204"
    MISSING_LAST_NAME = "205"
    MISSING_EMAIL = "206"
    EMAIL_VERIFICATION_REQUIRED = "207"
    
    # Resource (3xx)
    USER_NOT_FOUND_DB = "301"
    PROFILE_NOT_FOUND = "302"
    LEGAL_FIRM_NOT_FOUND = "303"
    RESOURCE_NOT_FOUND = "304"
    
    # Business Logic (4xx)
    USER_ALREADY_EXISTS = "401"
    INVALID_ROLE = "402"
    ADVISOR_ONLY_FEATURE = "403"
    CLIENT_ONLY_FEATURE = "404"
    DUPLICATE_SRA_NUMBER = "405"
    PROFILE_INCOMPLETE = "406"
    LEGAL_FIRM_ALREADY_EXISTS = "407"
    PROFILE_ALREADY_COMPLETED = "408"
    PROFILE_UPDATE_FORBIDDEN = "409"
    # System (5xx)
    INTERNAL_ERROR = "501"
    DATABASE_ERROR = "502"
    SERVICE_UNAVAILABLE = "503"         
    REQUEST_TIMEOUT = "504"
    CLERK_UNAVAILABLE = "505"
    WEBHOOK_PROCESSING_FAILED = "506"

class ErrorMessages:
    """Centralized error messages"""
    
    MESSAGES = {
        ErrorCode.MISSING_TOKEN: {
            "user": "Please log in to continue",
            "developer": "Missing Bearer token in Authorization header",
            "status": 401
        },
        ErrorCode.INVALID_TOKEN: {
            "user": "Your session has expired. Please log in again",
            "developer": "JWT token expired or invalid",
            "status": 401
        },
        ErrorCode.ROLE_MISMATCH: {
            "user": "Access denied. Please use the correct login page",
            "developer": "Role mismatch - wrong login endpoint used",
            "status": 403
        },
        ErrorCode.INVALID_SIGNATURE: {
            "user": "Unauthorized access",
            "developer": "Invalid JWT token signature",
            "status": 401
        },
        ErrorCode.INVALID_AZP: {
            "user": "Access denied",
            "developer": "Invalid azp (authorized party) in JWT",
            "status": 403
        },
        ErrorCode.UNSAFE_ROLE: {
            "user": "There is some issue with your login, contact administrator",
            "developer": "User role is in unsafe_metadata - webhook failed during signup",
            "status": 403
        },
        ErrorCode.USER_NOT_FOUND: {
            "user": "Please complete your signup first",
            "developer": "User not found in database",
            "status": 404
        },
        ErrorCode.ACCOUNT_DEACTIVATED: {
            "user": "Your account has been deactivated",
            "developer": "User account is_active=false",
            "status": 403
        },
        ErrorCode.INVALID_WEBHOOK: {
            "user": "Invalid webhook request",
            "developer": "Webhook signature verification failed",
            "status": 401
        },
        ErrorCode.AUTH_SERVICE_UNAVAILABLE: {
            "user": "Authentication service unavailable",
            "developer": "CLERK_WEBHOOK_SECRET not configured",
            "status": 503
        },
        ErrorCode.ROLE_TEMPLATE_SYNTAX: {
            "user": "Unable to verify your role. Please try again",
            "developer": "Role field is empty or contains template syntax",
            "status": 403
        },
        ErrorCode.NO_ROLE_FOUND: {
            "user": "Account setup incomplete. Please contact support",
            "developer": "No role found in JWT token",
            "status": 403
        },
        ErrorCode.INVALID_EMAIL: {
            "user": "Please enter a valid email address",
            "developer": "Email format validation failed",
            "status": 400
        },
        ErrorCode.INVALID_PASSWORD: {
            "user": "Password must be at least 8 characters with uppercase, lowercase, number and special character",
            "developer": "Password complexity requirements not met",
            "status": 400
        },
        ErrorCode.PASSWORD_MISMATCH: {
            "user": "Passwords do not match",
            "developer": "Password confirmation mismatch",
            "status": 400
        },
        ErrorCode.USER_ALREADY_EXISTS: {
            "user": "You already have an account. Please log in",
            "developer": "User already exists with this email",
            "status": 400
        },
        ErrorCode.INVALID_ROLE: {
            "user": "Invalid role specified",
            "developer": "Role must be 'client' or 'advisor'",
            "status": 400
        },
        ErrorCode.INTERNAL_ERROR: {
            "user": "Something went wrong. Please try again",
            "developer": "Internal server error",
            "status": 500
        },
        ErrorCode.DATABASE_ERROR: {
            "user": "Database connection failed",
            "developer": "Unable to connect to database",
            "status": 503
        },
        ErrorCode.SERVICE_UNAVAILABLE: {
            "user": "Service temporarily unavailable",
            "developer": "Backend service unreachable",
            "status": 503
        },
        ErrorCode.REQUEST_TIMEOUT: {
            "user": "Request timeout",
            "developer": "Operation took too long",
            "status": 504
        },
        ErrorCode.CLERK_UNAVAILABLE: {
            "user": "Authentication service unavailable",
            "developer": "Clerk API unreachable",
            "status": 503
        },
        ErrorCode.WEBHOOK_PROCESSING_FAILED: {
            "user": "Failed to process webhook",
            "developer": "Webhook processing failed after signature validation",
            "status": 500
        },
        ErrorCode.DUPLICATE_SRA_NUMBER: {
            "user": "SRA number already exists",
            "developer": "Another advisor is already registered with this SRA number",
            "status": 400
        },
        ErrorCode.PROFILE_INCOMPLETE: {
            "user": "Profile completion required",
            "developer": "Advisor profile is incomplete - missing required fields",
            "status": 400
        },
        ErrorCode.LEGAL_FIRM_ALREADY_EXISTS: {
            "user": "Legal firm name already exists",
            "developer": "A legal firm with this name is already registered",
            "status": 400
        },
        ErrorCode.PROFILE_ALREADY_COMPLETED: {
            "user": "Your advisor profile has already been completed and cannot be modified",
            "developer": "Advisor profile already exists - profile completion is a one-time operation",
            "status": 400
        },
        ErrorCode.PROFILE_UPDATE_FORBIDDEN: {
            "user": "Cannot update verified advisor profile",
            "developer": "Advisor profile is already verified and cannot be updated",
            "status": 403
        }
    }
    
    @classmethod
    def get_error_response(cls, error_code: ErrorCode, additional_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Get formatted error response"""
        error_info = cls.MESSAGES.get(error_code, {
            "user": "An error occurred",
            "developer": "Unknown error",
            "status": 500
        })
        
        response = {
            "error_code": error_code.value,
            "message": error_info["user"],
            "developer_message": error_info["developer"]
        }
        
        if additional_info:
            response.update(additional_info)
            
        return response
    
    @classmethod
    def get_status_code(cls, error_code: ErrorCode) -> int:
        """Get HTTP status code for error"""
        error_info = cls.MESSAGES.get(error_code, {"status": 500})
        return error_info["status"]

def raise_api_error(error_code: ErrorCode, additional_info: Optional[Dict[str, Any]] = None):
    """Raise a standardized API error"""
    error_response = ErrorMessages.get_error_response(error_code, additional_info)
    status_code = ErrorMessages.get_status_code(error_code)
    
    raise HTTPException(
        status_code=status_code,
        detail=error_response
    )

async def api_exception_handler(request: Request, exc: Exception):
    """Global exception handler that ensure all errors follow our standard format"""
    if hasattr(exc,'detail') and isinstance(exc.detail, dict) and 'error_code' in exc.detail:
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.detail
        )
    
    return JSONResponse(
        status_code=500,
        content={
            "error_code": ErrorCode.INTERNAL_ERROR.value,
            "message": "An unexpected error occurred",
            "developer_message": str(exc)
        }
    )
# Usage example:
# from app.core.errors import raise_api_error, ErrorCode
# raise_api_error(ErrorCode.ROLE_MISMATCH)
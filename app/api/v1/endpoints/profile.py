from fastapi import APIRouter, Depends, Request, HTTPException, Header
from pydantic import BaseModel
from app.core.auth.auth import verify_token
from app.core.errors import raise_api_error, ErrorCode
from typing import Optional
import os
import time
import logging
from clerk_backend_api import Clerk

clerk = Clerk(bearer_auth=os.getenv("CLERK_SECRET_KEY"))

router = APIRouter()
logger = logging.getLogger(__name__)

class MessagePayload(BaseModel):
    publicMetadata: dict = {}
    privateMetadata: dict = {}

@router.get("/me")
async def get_me(
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role")
):
    """Get current user information from headers"""
    
    # === TIMING ANALYSIS START ===
    endpoint_start_time = time.time()
    logger.info(f"[TIMING] STAGE 6: Backend /me START for user: {x_user_id}")

    if not x_user_id:
        raise_api_error(ErrorCode.MISSING_TOKEN)

    # Response building timing
    response_start_time = time.time()
    logger.info("[TIMING] Response building START")
    
    response_data = {
        "id": x_user_id,
        "email": x_user_email,
        "role": x_user_role
    }
    
    response_end_time = time.time()
    response_duration = (response_end_time - response_start_time) * 1000
    logger.info(f"[TIMING] Response building COMPLETED in {response_duration:.2f}ms")

    # Total endpoint timing
    endpoint_end_time = time.time()
    endpoint_total_duration = (endpoint_end_time - endpoint_start_time) * 1000
    
    logger.info(f"[TIMING] STAGE 6: Backend /me COMPLETED in {endpoint_total_duration:.2f}ms")
    logger.info(f"[TIMING] User info retrieved: {x_user_email} (role: {x_user_role})")

    return response_data



@router.post("/profile")
async def update_metadata(
    payload: MessagePayload,
    user=Depends(verify_token)
):
    """Update user metadata in Clerk"""
    try:
        clerk.users.update_metadata(
            user_id=user.get("user_id"),
            public_metadata=payload.publicMetadata,
            private_metadata=payload.privateMetadata
        )
        return {
            "message": "Metadata updated successfully",
            "user_id": user.get("user_id"),
            "public_metadata": payload.publicMetadata,
            "private_metadata": payload.privateMetadata
        }
    except Exception as e:
        raise_api_error(ErrorCode.CLERK_UNAVAILABLE, {
            "details": str(e)
        })

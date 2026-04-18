from fastapi import APIRouter, Depends, Header, HTTPException
from sqlmodel import Session
from app.database.session import get_db
from app.core.services.advisor_service import (
    AdvisorService, AdvisorListResponse, AdvisorDetailResponse,
    AdvisorCompletionStatus, LegalFirmListResponse, LegalFirmResponse,
    LegalFirmCreateRequest, AdvisorProfileCompleteRequest
)
from app.database.repositories.advisor_repository import AdvisorRepository
from app.database.repositories.user_repository import UserRepository
from app.database.repositories.legalfirm_repository import LegalfirmRepository
from app.core.dependencies import get_current_user, require_advisor
from app.models.user import User
from typing import Optional
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


def get_advisor_service(session: Session = Depends(get_db)) -> AdvisorService:
    """Dependency to create AdvisorService with repositories"""
    advisor_repo = AdvisorRepository(session)
    user_repo = UserRepository(session)
    legalfirm_repo = LegalfirmRepository(session)
    return AdvisorService(advisor_repo, user_repo, legalfirm_repo)


@router.get("/advisors", response_model=AdvisorListResponse)
async def get_advisors(
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    specialization: Optional[str] = None,
    status: str = "available",
    limit: int = 50,
    offset: int = 0,
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Get list of advisors with optional filtering"""
    logger.info(f"Getting advisors for user: {x_user_id}")

    return advisor_service.get_advisors(
        specialization=specialization,
        status=status,
        limit=limit,
        offset=offset
    )


@router.get("/advisors/{advisor_id}", response_model=AdvisorDetailResponse)
async def get_advisor_by_id(
    advisor_id: str,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Get detailed advisor information by ID"""
    logger.info(f"Getting advisor {advisor_id} for user: {x_user_id}")

    return advisor_service.get_advisor_by_id(advisor_id)


@router.get("/profile/advisor/completion-status", response_model=AdvisorCompletionStatus)
async def get_advisor_completion_status(
    current_user: User = Depends(require_advisor),
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Get advisor profile completion status"""
    logger.info(f"Getting completion status for advisor: {current_user.clerk_id}")
    return advisor_service.get_advisor_completion_status(current_user)


@router.get("/legalfirms", response_model=LegalFirmListResponse)
async def get_legal_firms(
    current_user: User = Depends(get_current_user),
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Get all active legal firms"""
    logger.info(f"Getting legal firms for user: {current_user.clerk_id}")
    return advisor_service.get_legal_firms()


@router.post("/legalfirms", response_model=LegalFirmResponse)
async def create_legal_firm(
    request: LegalFirmCreateRequest,
    current_user: User = Depends(require_advisor),
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Create a new legal firm"""
    logger.info(f"Creating legal firm for user: {current_user.clerk_id}")
    return advisor_service.create_legal_firm(request)


@router.post("/profile/advisor/complete", response_model=AdvisorDetailResponse)
async def complete_advisor_profile(
    request: AdvisorProfileCompleteRequest,
    current_user: User = Depends(require_advisor),
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Complete advisor profile"""
    logger.info(f"Completing advisor profile for user: {current_user.clerk_id}")
    return advisor_service.complete_advisor_profile(current_user, request)

@router.put("/profile/advisor/update", response_model=AdvisorDetailResponse)
async def update_advisor_profile(
    request: AdvisorProfileCompleteRequest,
    current_user: User = Depends(require_advisor),
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Update advisor profile"""
    logger.info(f"Updating advisor profile for user: {current_user.clerk_id}")
    return advisor_service.update_advisor_profile(current_user, request)


@router.get("/profile/advisor", response_model=AdvisorDetailResponse)
async def get_advisor_profile(
    current_user: User = Depends(require_advisor),
    advisor_service: AdvisorService = Depends(get_advisor_service)
):
    """Get current advisor profile"""
    logger.info(f"Getting advisor profile for user: {current_user.clerk_id}")
    return advisor_service.get_advisor_profile(current_user)


@router.get("/advisors/check-sra/{sra_number}")
async def check_sra_number(
    sra_number: str,
    session: Session = Depends(get_db)
):
    """Check if SRA number exists in the database"""
    logger.info(f"Checking SRA number: {sra_number}")
    
    advisor_repo = AdvisorRepository(session)
    advisor = advisor_repo.get_by_sra_number(sra_number)
    
    return {"exists": advisor is not None}
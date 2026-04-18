from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session
from typing import List
from app.database.session import get_db
from app.models.user import User
from app.core.dependencies import get_current_user, require_client
from app.core.services.case_service import CaseService, CaseResponse, AssignAdvisorRequest, CreateCaseRequest
from app.database.repositories.case_repository import CaseRepository
from pydantic import UUID4
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


def get_case_service(session: Session = Depends(get_db)) -> CaseService:
    """Dependency to create CaseService with CaseRepository"""
    case_repo = CaseRepository(session)
    return CaseService(case_repo)

@router.get("/cases", response_model=List[CaseResponse])
async def get_user_cases( current_user: User = Depends(get_current_user), case_service: CaseService = Depends(get_case_service) ):
    """Get cases based on user role - clients see their cases, advisors see assigned cases"""
    return case_service.get_user_cases(current_user)

@router.get("/cases/{case_id}", response_model=CaseResponse)
async def get_case( case_id: UUID4, current_user: User = Depends(get_current_user), case_service: CaseService = Depends(get_case_service) ):
    """Get specific case details"""
    try:
        return case_service.get_case_by_id(case_id, current_user)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    
@router.post("/cases/{case_id}/assign-advisor")
async def assign_advisor_to_case( case_id: UUID4, request: AssignAdvisorRequest, current_user: User = Depends(require_client), case_service: CaseService = Depends(get_case_service)):
    """Assign an advisor to a case (client only)"""
    try:
        return await case_service.assign_advisor_to_case(case_id, request.advisor_id, current_user)
    except ValueError as e:
        if "not found" in str(e).lower():
            raise HTTPException(status_code=404, detail=str(e))
        else:
            raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    
@router.post("/cases/client/create", response_model=CaseResponse)
async def create_case( request: CreateCaseRequest, current_user: User = Depends(require_client), case_service: CaseService = Depends(get_case_service)):
    """Allow client to create a new case for themselves"""
    try:
        return case_service.create_case_for_client(
            client_id=current_user.id,
            case_data=request.dict()
        )
    except Exception as e:
        logger.error(f"Error creating case for client {current_user.id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to create case")
    
async def create_default_case_for_client(client_id: UUID4, session: Session) -> None:
    """Create a default case for a new client - called during user creation"""
    case_repo = CaseRepository(session)
    case_service = CaseService(case_repo)
    case_service.create_default_case_for_client(client_id)
    
    
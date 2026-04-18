from fastapi import APIRouter, Depends, HTTPException, Path
from sqlmodel import Session
from typing import Optional
from pydantic import UUID4
from app.database.session import get_db
from app.models.user import User
from app.core.dependencies import get_current_user
from app.core.services.form_e_service import FormEService
from app.core.services.form_e_schemas import (
    FormEResponse,
    FormEHistoryResponse,
    FormEVersionResponse,
    SubmitFormERequest
)
from app.database.repositories.form_e_repository import FormERepository
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


def get_form_e_service(session: Session = Depends(get_db)) -> FormEService:
    """Dependency to create FormEService with FormERepository"""
    form_e_repo = FormERepository(session)
    return FormEService(form_e_repo)


@router.get("/cases/{case_id}/form-e", response_model=Optional[FormEResponse])
async def get_form_e(
    case_id: UUID4 = Path(..., description="Case ID"),
    current_user: User = Depends(get_current_user),
    service: FormEService = Depends(get_form_e_service)
) -> Optional[FormEResponse]:
    """
    Get current Form E data for a specific case.
    
    - **case_id**: The ID of the case
    - Returns current submitted Form E data (null if never submitted)
    """
    try:
        return await service.get_form_e(case_id, current_user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting Form E for case {case_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/cases/{case_id}/form-e/submit", response_model=FormEResponse)
async def submit_form_e(
    case_id: UUID4 = Path(..., description="Case ID"),
    request: SubmitFormERequest = ...,
    current_user: User = Depends(get_current_user),
    service: FormEService = Depends(get_form_e_service)
) -> FormEResponse:
    """
    Submit complete Form E data for the case.
    
    - **case_id**: The ID of the case
    - **request**: Complete form data with all sections
    - Archives previous version if exists
    - Creates new submission or updates current one
    - Sends notifications to other parties in the case
    """
    try:
        return await service.submit_form(case_id, request, current_user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error submitting Form E for case {case_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/cases/{case_id}/form-e/history", response_model=FormEHistoryResponse)
async def get_form_e_history(
    case_id: UUID4 = Path(..., description="Case ID"),
    current_user: User = Depends(get_current_user),
    service: FormEService = Depends(get_form_e_service)
) -> FormEHistoryResponse:
    """
    Get Form E submission history for a case.
    
    - **case_id**: The ID of the case
    - Returns list of all previous submitted versions
    - Includes version numbers and submission timestamps
    - Shows who submitted each version
    """
    try:
        return await service.get_history(case_id, current_user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting Form E history for case {case_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/cases/{case_id}/form-e/history/{version}", response_model=FormEVersionResponse)
async def get_form_e_version(
    case_id: UUID4 = Path(..., description="Case ID"),
    version: int = Path(..., description="Version number", ge=1),
    current_user: User = Depends(get_current_user),
    service: FormEService = Depends(get_form_e_service)
) -> FormEVersionResponse:
    """
    Get a specific version of Form E.
    
    - **case_id**: The ID of the case
    - **version**: The version number to retrieve
    - Returns Form E data as it existed at that version
    - Useful for comparing changes or reviewing historical data
    """
    try:
        return await service.get_version(case_id, version, current_user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting Form E version {version} for case {case_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")
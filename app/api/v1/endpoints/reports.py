from fastapi import APIRouter, Depends, Path, Query, Response
from sqlmodel import Session
from typing import Optional
from pydantic import UUID4
from app.database.session import get_db
from app.models.user import User
from app.core.dependencies import get_current_user
from app.core.services.legal_report_service import LegalReportService
from app.core.services.legal_report_schemas import (
    CreateReportRequest,
    UpdateReportRequest,
    LegalReportResponse
)
from app.database.repositories.legal_report_repository import LegalReportRepository
from app.database.repositories.form_e_repository import FormERepository
from app.core.services.summary_service import SummaryService
from app.core.services.chat_service import ChatService
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


def get_legal_report_service(session: Session = Depends(get_db)) -> LegalReportService:
    """Dependency to create LegalReportService"""
    report_repo = LegalReportRepository(session)
    form_e_repo = FormERepository(session)
    summary_service = SummaryService(session)
    chat_service = ChatService(session)
    return LegalReportService(report_repo, form_e_repo, summary_service, chat_service)


@router.post("/cases/{case_id}/reports", response_model=LegalReportResponse)
async def create_legal_reports(
    case_id: UUID4 = Path(..., description="Case ID"),
    request: CreateReportRequest = CreateReportRequest(),
    current_user: User = Depends(get_current_user),
    service: LegalReportService = Depends(get_legal_report_service)
) -> LegalReportResponse:
    """
    Create new legal reports for a case.
    
    Automatically gathers all required data from the database:
    - Chat conversation summaries
    - Form E financial disclosure data
    - Case information
    
    Generates both judgment and explanatory reports using AI.
    """
    logger.info(f"[DEBUG] Create reports endpoint called - case_id: {case_id}, user_id: {current_user.id}")
    logger.info(f"[DEBUG] Request: {request}")
    
    try:
        logger.info(f"[DEBUG] Calling service.create_reports...")
        result = await service.create_reports(case_id, current_user, request)
        logger.info(f"[DEBUG] Service call successful, returning result")
        return result
    except Exception as e:
        logger.error(f"[DEBUG] Error in create_legal_reports: {e}")
        logger.error(f"[DEBUG] Exception type: {type(e)}")
        import traceback
        logger.error(f"[DEBUG] Traceback: {traceback.format_exc()}")
        raise


@router.put("/cases/{case_id}/reports", response_model=LegalReportResponse)
async def update_legal_reports(
    case_id: UUID4 = Path(..., description="Case ID"),
    request: UpdateReportRequest = UpdateReportRequest(),
    current_user: User = Depends(get_current_user),
    service: LegalReportService = Depends(get_legal_report_service)
) -> LegalReportResponse:
    """
    Update/regenerate existing legal reports for a case.
    
    Automatically gathers fresh data from the database and regenerates both reports.
    """
    return await service.update_reports(case_id, current_user, request)


@router.get("/cases/{case_id}/reports")
async def get_reports(
    case_id: UUID4 = Path(..., description="Case ID"),
    type: Optional[str] = None,  # Simplified query parameter like admin endpoints
    current_user: User = Depends(get_current_user),
    service: LegalReportService = Depends(get_legal_report_service),
    response: Response = Response()
):
    """
    Get legal reports for a case with optional filtering.
    
    - No type parameter: Returns full reports (both judgment and explanatory if user has access)
    - type=judgment: Returns judgment report only
    - type=explanatory: Returns explanatory report only (assigned advisor only)
    - type=status: Returns report status and user permissions
    """
    logger.info(f"[DEBUG] Reports endpoint called - case_id: {case_id}, type: '{type}' (type: {type.__class__.__name__}), user_id: {current_user.id}")
    logger.info(f"[DEBUG] Query parameter comparison - type == 'status': {type == 'status'}")
    logger.info(f"[DEBUG] Query parameter repr: {repr(type)}")
    
    if type == "judgment":
        result = await service.get_judgment_report(case_id, current_user)
        if result is None:
            response.status_code = 404
            return {"message": "No judgment report found for this case"}
        return result
    elif type == "explanatory":
        result = await service.get_explanatory_report(case_id, current_user)
        if result is None:
            response.status_code = 404
            return {"message": "No explanatory report found for this case"}
        return result
    elif type == "status":
        # Status endpoint always returns status information, never None
        logger.info(f"[DEBUG] Status request for case_id: {case_id}, user_id: {current_user.id}")
        try:
            result = service.get_report_status(case_id, current_user)
            logger.info(f"[DEBUG] Status result: {result}")
            return result
        except Exception as e:
            logger.error(f"[DEBUG] Status endpoint error: {e}")
            logger.error(f"[DEBUG] Exception type: {type(e)}")
            import traceback
            logger.error(f"[DEBUG] Traceback: {traceback.format_exc()}")
            # Return fallback response
            from app.core.services.legal_report_schemas import ReportStatusResponse
            return ReportStatusResponse(
                case_id=case_id,
                has_reports=False,
                current_version=None,
                last_updated=None,
                created_by=None,
                judgment_report_available=False,
                explanatory_report_available=False,
                user_can_access_judgment=False,
                user_can_access_explanatory=False,
                user_can_create_update=False
            )
    else:
        logger.info(f"[DEBUG] Taking ELSE branch - getting current reports for case_id: {case_id}")
        result = await service.get_current_reports(case_id, current_user)
        logger.info(f"[DEBUG] get_current_reports returned: {result}")
        if result is None:
            logger.info(f"[DEBUG] Returning 404 - No reports found for this case")
            response.status_code = 404
            return {"message": "No reports found for this case"}
        return result


@router.get("/cases/{case_id}/reports/history")
async def get_report_history(
    case_id: UUID4 = Path(..., description="Case ID"),
    version: Optional[int] = Query(None, description="Specific version number to retrieve"),
    current_user: User = Depends(get_current_user),
    service: LegalReportService = Depends(get_legal_report_service)
):
    """
    Get report history or specific version.
    
    - No version parameter: Returns complete history of all versions
    - version=N: Returns specific version N of the reports
    """
    if version is not None:
        return await service.get_report_version(case_id, version, current_user)
    else:
        return service.get_report_history(case_id, current_user)
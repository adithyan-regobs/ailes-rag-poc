from pydantic import BaseModel, UUID4
from typing import Optional, List, Dict, Any
from datetime import datetime


# Request models (simplified - no data input needed)
class CreateReportRequest(BaseModel):
    """Request to create new legal reports"""
    include_legal_laws: bool = True
    legal_laws_context: Optional[str] = None  # Optional custom legal context


class UpdateReportRequest(BaseModel):
    """Request to regenerate/update existing reports"""
    change_description: Optional[str] = None
    include_legal_laws: bool = True
    legal_laws_context: Optional[str] = None


# Response models
class LegalReportResponse(BaseModel):
    """Response for legal report data"""
    id: UUID4
    case_id: UUID4
    judgment_report: str
    explanatory_report: Optional[str] = None
    version: int
    is_current: bool
    status: str
    created_at: datetime
    updated_at: datetime
    created_by_user_name: Optional[str] = None

    class Config:
        from_attributes = True


class JudgmentReportResponse(BaseModel):
    """Response for judgment report only"""
    id: UUID4
    case_id: UUID4
    judgment_report: str
    version: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ExplanatoryReportResponse(BaseModel):
    """Response for explanatory report only"""
    id: UUID4
    case_id: UUID4
    explanatory_report: str
    version: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ReportHistoryEntry(BaseModel):
    """Individual history entry"""
    id: UUID4
    version: int
    change_description: Optional[str]
    changed_fields: Optional[List[str]]
    created_at: datetime
    changed_by_user_name: str

    class Config:
        from_attributes = True


class ReportHistoryResponse(BaseModel):
    """Response for report history"""
    case_id: UUID4
    current_version: int
    history: List[ReportHistoryEntry]

    class Config:
        from_attributes = True


class ReportVersionResponse(BaseModel):
    """Response for specific report version"""
    version: int
    judgment_report: str
    explanatory_report: Optional[str]
    created_at: datetime
    changed_by_user_name: str

    class Config:
        from_attributes = True


class ReportStatusResponse(BaseModel):
    """Response for report status/summary"""
    case_id: UUID4
    has_reports: bool
    current_version: Optional[int] = None
    last_updated: Optional[datetime] = None
    created_by: Optional[str] = None
    judgment_report_available: bool = False
    explanatory_report_available: bool = False
    user_can_access_judgment: bool = False
    user_can_access_explanatory: bool = False
    user_can_create_update: bool = False

    class Config:
        from_attributes = True


# Internal data transfer models
class ReportGenerationData(BaseModel):
    """Internal model for data used in report generation"""
    chat_summary: str
    form_e_data: Optional[Dict[str, Any]] = None
    legal_laws: Optional[str] = None
    advisor_conversation: Optional[str] = None
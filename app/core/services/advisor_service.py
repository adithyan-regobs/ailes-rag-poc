from typing import List, Optional
from pydantic import BaseModel
from app.database.repositories.advisor_repository import AdvisorRepository
from app.database.repositories.user_repository import UserRepository
from app.database.repositories.legalfirm_repository import LegalfirmRepository
from app.models.user import User
from app.models.advisor import Advisor
from app.models.legalfirm import Legalfirm
from app.core.errors import raise_api_error, ErrorCode
from datetime import datetime
import logging
import uuid

logger = logging.getLogger(__name__)

class LegalFirmInfo(BaseModel):
    name: Optional[str] = None
    domain: Optional[str] = None
    contact_email: Optional[str] = None
    
class AdvisorResponse(BaseModel):
    id: str
    specialization: Optional[str] = None
    bio: Optional[str] = None
    website: Optional[str] = None
    sra_number: Optional[str] = None
    status: str
    is_verified: bool = False
    avg_rating: Optional[float] = None
    total_reviews: int
    first_name: str
    last_name: str
    email: str
    legal_firm: Optional[LegalFirmInfo] = None
    
class AdvisorDetailResponse(AdvisorResponse):
    created_at: Optional[str] = None
    profile_data: Optional[dict] = None
    
class AdvisorListResponse(BaseModel):
    advisors: List[AdvisorResponse]
    total_count: int
    offset: int
    limit: int
    filters_applied: dict
    
class AdvisorCompletionStatus(BaseModel):
    is_completed: bool
    completion_percentage: float
    missing_fields: List[str]
    has_advisor_profile: bool
    required_fields: List[str]

class LegalFirmResponse(BaseModel):
    id: str
    name: str
    domain: Optional[str] = None
    contact_email: Optional[str] = None
    status: str
    created_at: str
    updated_at: Optional[str] = None

class LegalFirmListResponse(BaseModel):
    legal_firms: List[LegalFirmResponse]
    total_count: int

class LegalFirmCreateRequest(BaseModel):
    name: str
    domain: Optional[str] = None
    contact_email: Optional[str] = None

class AdvisorProfileCompleteRequest(BaseModel):
    specialization: str
    bio: Optional[str] = None
    website: Optional[str] = None
    sra_number: str
    legal_firm_id: Optional[str] = None
    new_legal_firm: Optional[LegalFirmCreateRequest] = None

class AdvisorService:
    def __init__(self, advisor_repo: AdvisorRepository, user_repo: UserRepository, legalfirm_repo: LegalfirmRepository):
        self.advisor_repo = advisor_repo
        self.user_repo = user_repo
        self.legalfirm_repo = legalfirm_repo
        
    def get_advisors(self, specialization: Optional[str] = None, status: str = "available", limit: int = 50, offset: int = 0) -> AdvisorListResponse:
        """Get list of verified advisors with optional filtering"""
        
        # Get advisors from repository
        advisors = self.advisor_repo.get_verified_advisors(
            specialization=specialization,
            status=status,
            limit=limit,
            offset=offset
        )
        
        # Transform to response model
        advisors_list = []
        for advisor in advisors:
            user = advisor.user
            legal_firm = user.legalfirm if user else None
            
            advisor_response = AdvisorResponse(
                id=str(advisor.id),
                specialization=advisor.specialization,
                bio=advisor.bio,
                website=advisor.website,
                sra_number=advisor.sra_number,
                status=advisor.status,
                is_verified=advisor.is_verified,
                avg_rating=float(advisor.avg_rating) if advisor.avg_rating else None,
                total_reviews=advisor.total_reviews,
                first_name=user.first_name,
                last_name=user.last_name,
                email=user.email,
                legal_firm=LegalFirmInfo(
                    name=legal_firm.name if legal_firm else None,
                    domain=legal_firm.domain if legal_firm else None
                ) if legal_firm else None
            )
            advisors_list.append(advisor_response)
        
        return AdvisorListResponse(
            advisors=advisors_list,
            total_count=len(advisors_list),
            offset=offset,
            limit=limit,
            filters_applied={
                "specialization": specialization,
                "status": status
            }
        )
        
    def get_advisor_by_id(self, advisor_id: str) -> AdvisorDetailResponse:
        """Get detailed advisor information by ID"""
        
        # Get advisor from repository
        advisor = self.advisor_repo.get_verified_advisor_by_id(advisor_id)
        if not advisor:
            logger.warning(f"Advisor not found: {advisor_id}")
            raise_api_error(ErrorCode.RESOURCE_NOT_FOUND, {
                "resource": "advisor",
                "id": advisor_id
            })
            
        # Check if associated user is active
        user = advisor.user
        if not user or not user.is_active:
            logger.warning(f"Advisor user inactive: {advisor_id}")
            raise_api_error(ErrorCode.ACCOUNT_DEACTIVATED)

        legal_firm = user.legalfirm
        
        # Transform to detailed response model
        return AdvisorDetailResponse(
            id=str(advisor.id),
            specialization=advisor.specialization,
            bio=advisor.bio,
            website=advisor.website,
            sra_number=advisor.sra_number,
            status=advisor.status,
            is_verified=advisor.is_verified,
            avg_rating=float(advisor.avg_rating) if advisor.avg_rating else None,
            total_reviews=advisor.total_reviews,
            created_at=advisor.created_at.isoformat() if advisor.created_at else None,
            first_name=user.first_name,
            last_name=user.last_name,
            email=user.email,
            profile_data=user.profile_data,
            legal_firm=LegalFirmInfo(
                name=legal_firm.name if legal_firm else None,
                domain=legal_firm.domain if legal_firm else None,
                contact_email=legal_firm.contact_email if legal_firm else None
            ) if legal_firm else None
        )

    def get_advisor_completion_status(self, user: User) -> AdvisorCompletionStatus:
        """Get advisor profile completion status"""
        # Check if user is an advisor
        if user.role.value != "advisor":
            raise_api_error(ErrorCode.ROLE_MISMATCH, {
                "expected_role": "advisor",
                "actual_role": user.role.value
            })
        
        # Define required fields for completion
        required_fields = ["specialization", "sra_number", "legal_firm"]
        missing_fields = []
        has_advisor_profile = bool(user.advisor_profile)
        
        if not has_advisor_profile:
            missing_fields = required_fields
        else:
            advisor = user.advisor_profile
            if not advisor.specialization:
                missing_fields.append("specialization")
            if not advisor.sra_number:
                missing_fields.append("sra_number")
            if not user.legalfirm_id:
                missing_fields.append("legal_firm")
        
        completion_percentage = ((len(required_fields) - len(missing_fields)) / len(required_fields)) * 100
        is_completed = len(missing_fields) == 0
        
        return AdvisorCompletionStatus(
            is_completed=is_completed,
            completion_percentage=completion_percentage,
            missing_fields=missing_fields,
            has_advisor_profile=has_advisor_profile,
            required_fields=required_fields
        )
    
    def get_legal_firms(self) -> LegalFirmListResponse:
        """Get all active legal firms"""
        legal_firms = self.legalfirm_repo.get_active_firms()
        
        legal_firms_list = [
            LegalFirmResponse(
                id=str(firm.id),
                name=firm.name,
                domain=firm.domain,
                contact_email=firm.contact_email,
                status=firm.status,
                created_at=firm.created_at.isoformat() if firm.created_at else "",
                updated_at=firm.updated_at.isoformat() if firm.updated_at else None
            )
            for firm in legal_firms
        ]
        
        return LegalFirmListResponse(
            legal_firms=legal_firms_list,
            total_count=len(legal_firms_list)
        )
    
    def create_legal_firm(self, request: LegalFirmCreateRequest) -> LegalFirmResponse:
        """Create a new legal firm"""
        # Check if legal firm with same name already exists
        existing_firm = self.legalfirm_repo.get_by_name(request.name)
        if existing_firm:
            raise_api_error(ErrorCode.LEGAL_FIRM_ALREADY_EXISTS, {
                "resource": "legal_firm",
                "field": "name",
                "value": request.name
            })
        
        # Create new legal firm
        new_firm = self.legalfirm_repo.create_firm(
            name=request.name,
            domain=request.domain,
            contact_email=request.contact_email
        )
        
        return LegalFirmResponse(
            id=str(new_firm.id),
            name=new_firm.name,
            domain=new_firm.domain,
            contact_email=new_firm.contact_email,
            status=new_firm.status,
            created_at=new_firm.created_at.isoformat() if new_firm.created_at else "",
            updated_at=new_firm.updated_at.isoformat() if new_firm.updated_at else None
        )
    
    def complete_advisor_profile(self, user: User, request: AdvisorProfileCompleteRequest) -> AdvisorDetailResponse:
        """Complete advisor profile"""
        # Check if user is an advisor
        if user.role.value != "advisor":
            raise_api_error(ErrorCode.ROLE_MISMATCH, {
                "expected_role": "advisor",
                "actual_role": user.role.value
            })
        
        # Check if advisor profile already exists
        if user.advisor_profile:
            raise_api_error(ErrorCode.PROFILE_ALREADY_COMPLETED, {
                "details": "Advisor profile has already been completed and cannot be modified"
            })
        
        # Check if SRA number already exists
        existing_advisor = self.advisor_repo.get_by_sra_number(request.sra_number)
        if existing_advisor:
            raise_api_error(ErrorCode.DUPLICATE_SRA_NUMBER, {
                "resource": "advisor",
                "field": "sra_number",
                "value": request.sra_number
            })
        
        # Handle legal firm selection or creation
        legal_firm_id = None
        if request.legal_firm_id:
            try:
                legal_firm_id = uuid.UUID(request.legal_firm_id)
            except ValueError:
                raise_api_error(ErrorCode.INVALID_TOKEN, {"details": "Invalid legal firm ID format"})
        elif request.new_legal_firm:
            new_firm = self.create_legal_firm(request.new_legal_firm)
            legal_firm_id = uuid.UUID(new_firm.id)
        else:
            raise_api_error(ErrorCode.PROFILE_INCOMPLETE, {"details": "Either legal_firm_id or new_legal_firm must be provided"})
        
        # Update user's legal firm
        user.legalfirm_id = legal_firm_id
        self.user_repo.update_user(user)
        
        # Create new advisor profile
        advisor = Advisor(
            id=user.id,
            specialization=request.specialization,
            bio=request.bio,
            website=request.website,
            sra_number=request.sra_number,
            status="available",
            is_verified=False
        )
        
        self.advisor_repo.session.add(advisor)
        self.advisor_repo.session.commit()
        self.advisor_repo.session.refresh(advisor)
        
        # Return updated advisor profile using get_advisor_profile which doesn't require verification
        return self.get_advisor_profile(user)
    
    def get_advisor_profile(self, user: User) -> AdvisorDetailResponse:
        """Get advisor profile for current user"""
        # Check if user is an advisor
        if user.role.value != "advisor":
            raise_api_error(ErrorCode.ROLE_MISMATCH, {
                "expected_role": "advisor",
                "actual_role": user.role.value
            })
        
        # Get advisor profile (may not exist yet for new advisors)
        advisor = user.advisor_profile
        legal_firm = user.legalfirm
        
        # Return profile with available data (some fields may be None if profile incomplete)
        return AdvisorDetailResponse(
            id=str(user.id),  # Use user.id instead of advisor.id for incomplete profiles
            specialization=advisor.specialization if advisor else None,
            bio=advisor.bio if advisor else None,
            website=advisor.website if advisor else None,
            sra_number=advisor.sra_number if advisor else None,
            status=advisor.status if advisor else "incomplete",
            is_verified=advisor.is_verified if advisor else False,
            avg_rating=float(advisor.avg_rating) if advisor and advisor.avg_rating else None,
            total_reviews=advisor.total_reviews if advisor else 0,
            created_at=advisor.created_at.isoformat() if advisor and advisor.created_at else None,
            first_name=user.first_name,
            last_name=user.last_name,
            email=user.email,
            profile_data=user.profile_data,
            legal_firm=LegalFirmInfo(
                name=legal_firm.name if legal_firm else None,
                domain=legal_firm.domain if legal_firm else None,
                contact_email=legal_firm.contact_email if legal_firm else None
            ) if legal_firm else None
        )
        
    def update_advisor_profile(self, user:User, request: AdvisorProfileCompleteRequest) -> AdvisorDetailResponse:
        """Update advisor profile"""
        # Check if user is an advisor
        if user.role.value != "advisor":
            raise_api_error(ErrorCode.ROLE_MISMATCH, {
                "expected_role": "advisor",
                "actual_role": user.role.value
            })
        
        # Check if advisor profile already exists   
        if not user.advisor_profile:
            raise_api_error(ErrorCode.PROFILE_NOT_FOUND,{"details": "Advisor profile not found"})
            
        if user.advisor_profile.is_verified:
            raise_api_error(ErrorCode.PROFILE_UPDATE_FORBIDDEN, {"details": "Cannot update verified advisor profile"})
            
        advisor = user.advisor_profile
        
        # Check if SRA number already exists (exclude current user)
        if request.sra_number != advisor.sra_number:
            existing_advisor = self.advisor_repo.get_by_sra_number(request.sra_number, exclude_user_id=user.id)
            if existing_advisor:
                raise_api_error(ErrorCode.DUPLICATE_SRA_NUMBER, {
                    "resource": "advisor",
                    "field": "sra_number",
                    "value": request.sra_number
                })
        
        legal_firm_id = None
        if request.legal_firm_id:
            try:
                legal_firm_id = uuid.UUID(request.legal_firm_id)
            except ValueError:
                raise_api_error(ErrorCode.INVALID_TOKEN, {"details": "Invalid legal firm ID format"})
        elif request.new_legal_firm:
            new_firm = self.create_legal_firm(request.new_legal_firm)
            legal_firm_id = uuid.UUID(new_firm.id)
        else:
            raise_api_error(ErrorCode.PROFILE_INCOMPLETE, {"details": "Either legal_firm_id or new_legal_firm must be provided"})
            
        # Update user's legal firm
        user.legalfirm_id = legal_firm_id
        self.user_repo.update_user(user)
        
        # Update advisor profile
        advisor.specialization = request.specialization
        advisor.bio = request.bio
        advisor.website = request.website
        advisor.sra_number = request.sra_number
        advisor.updated_at = datetime.utcnow()
        
        self.advisor_repo.session.commit()
        self.advisor_repo.session.refresh(advisor)
        
        return self.get_advisor_profile(user)
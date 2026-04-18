from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, UUID4, Field
from app.models.case import Case
from app.models.user import User
from app.models.enums import UserRole
from app.database.repositories.case_repository import CaseRepository
from sqlalchemy.exc import IntegrityError
import logging
from app.core.email import notification_queue

logger = logging.getLogger(__name__)

class CaseResponse(BaseModel):
    id: UUID4
    case_number: str
    client_id: UUID4
    advisor_id: Optional[UUID4]
    status: str
    case_type: str
    title: Optional[str]
    description: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]
    client_name: Optional[str] = None
    client_email: Optional[str] = None
    advisor_name: Optional[str] = None
    advisor_email: Optional[str] = None
    
class CreateCaseRequest(BaseModel):
    case_type: str = Field(default="divorce", description="Type of case: divorce, custody, property, etc.")
    title: Optional[str] = Field(None, max_length=255, description="Case title")
    description: Optional[str] = Field(None, description="Case description")
    
class AssignAdvisorRequest(BaseModel):
    advisor_id: UUID4
    
class CaseService:
    def __init__(self, case_repo: CaseRepository):
        self.case_repo = case_repo
        
    def get_user_cases(self, current_user: User) -> List[CaseResponse]:
        """Get cases based on user role - clients see their cases, advisors see assigned cases"""

        if current_user.role == UserRole.CLIENT:
            cases = self.case_repo.get_cases_by_client_id(current_user.id)
        elif current_user.role == UserRole.ADVISOR:
            cases = self.case_repo.get_cases_by_advisor_id(current_user.id)
        else:
            cases = self.case_repo.get_all_cases()

        return self._build_case_responses(cases)
    
    def get_case_by_id(self, case_id: UUID4, current_user: User) -> CaseResponse:
        """Get specific case details with permission check"""

        case = self.case_repo.get_case_by_id(case_id)
        if not case:
            raise ValueError("Case not found")

        if not self.case_repo.has_access_to_case(case, current_user):
            raise PermissionError("Access denied")

        case_responses = self._build_case_responses([case])
        return case_responses[0]
    
    async def assign_advisor_to_case(self, case_id: UUID4, advisor_id: UUID4, current_user: User ) -> dict:
        """Assign an advisor to a case (client only)"""

        case = self.case_repo.get_case_by_id(case_id)
        if not case:
            raise ValueError("Case not found")

        if case.client_id != current_user.id:
            raise PermissionError("You can only assign advisors to your own cases")

        advisor = self.case_repo.get_user_by_id(advisor_id)
        if not advisor:
            raise ValueError("Advisor not found")

        if advisor.role != UserRole.ADVISOR:
            raise ValueError("User is not an advisor")

        case.advisor_id = advisor_id
        case.status = "active"
        case.updated_at = datetime.utcnow()

        updated_case = self.case_repo.update_case(case)

        logger.info(f"Client {current_user.email} assigned advisor {advisor.email} to case {case.case_number}")

        # Send email notification to advisor
        try:
            # Start notification queue if not running
            if not notification_queue.is_running:
                await notification_queue.start()
                
            assignment_date = datetime.now().strftime("%B %d, %Y at %I:%M %p")
            await notification_queue.send_advisor_selected_notification(
                advisor=advisor,
                client=current_user,
                case=updated_case,
                assignment_date=assignment_date
            )
            logger.info(f"Selection notification queued for advisor: {advisor.email}")
            
        except Exception as e:
            logger.error(f"Failed to queue advisor selection notification for {advisor.email}: {str(e)}")
            # Don't fail the assignment if email fails

        return {
            "message": "Advisor assigned successfully",
            "case_id": str(updated_case.id),
            "case_number": updated_case.case_number,
            "advisor_name": f"{advisor.first_name} {advisor.last_name}",
            "status": updated_case.status
        }
        
    def create_default_case_for_client(self, client_id: UUID4) -> Case:
        """Create a default case for a new client - called during user creation"""
        try:
            # Get next case number from database sequence (thread-safe)
            case_number = self.case_repo.get_next_case_number()

            new_case = Case(
                case_number=case_number,
                client_id=client_id,
                status="pending_advisor",
                case_type="divorce"
            )

            return self.case_repo.create_case(new_case)
        except Exception as e:
            logger.error(f"Failed to create default case for client {client_id}: {str(e)}")
            raise
    
    def create_case_for_client(self, client_id: UUID4, case_data: dict) -> CaseResponse:
        """Allow client to create a new case for themselves"""
        try:
            # Get next case number from database sequence (thread-safe)
            case_number = self.case_repo.get_next_case_number()

            # Create new case with client's data
            new_case = Case(
                case_number=case_number,
                client_id=client_id,
                status="pending_advisor",
                case_type=case_data.get("case_type", "divorce"),
                title=case_data.get("title"),
                description=case_data.get("description")
            )

            created_case = self.case_repo.create_case(new_case)
            logger.info(f"Client {client_id} created new case {case_number}")

            # Return formatted response
            case_responses = self._build_case_responses([created_case])
            return case_responses[0]
        except IntegrityError as e:
            logger.error(f"Integrity error creating case for client {client_id}: {str(e)}")
            # This should be extremely rare with sequences, but handle it gracefully
            raise ValueError("Failed to create case due to numbering conflict. Please try again.")
        except Exception as e:
            logger.error(f"Failed to create case for client {client_id}: {str(e)}")
            raise
    
    def _build_case_responses(self, cases: List[Case]) -> List[CaseResponse]:
        """Build CaseResponse objects with user information"""
        case_responses = []

        for case in cases:
            client = self.case_repo.get_user_by_id(case.client_id)
            client_name = f"{client.first_name} {client.last_name}" if client else None
            client_email = client.email if client else None

            advisor_name = None
            advisor_email = None
            if case.advisor_id:
                advisor = self.case_repo.get_user_by_id(case.advisor_id)
                if advisor:
                    advisor_name = f"{advisor.first_name} {advisor.last_name}"
                    advisor_email = advisor.email

            case_responses.append(CaseResponse(
                id=case.id,
                case_number=case.case_number,
                client_id=case.client_id,
                advisor_id=case.advisor_id,
                status=case.status,
                case_type=case.case_type,
                title=case.title,
                description=case.description,
                created_at=case.created_at,
                updated_at=case.updated_at,
                client_name=client_name,
                client_email=client_email,
                advisor_name=advisor_name,
                advisor_email=advisor_email
            ))

        return case_responses
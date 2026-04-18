from typing import List, Optional, Dict
from app.database.repositories.user_repository import UserRepository
from app.database.repositories.advisor_repository import AdvisorRepository
from app.database.repositories.legalfirm_repository import LegalfirmRepository
from app.database.repositories.client_repository import ClientRepository
from app.models.case import Case
from app.models.user import User
from app.models.advisor import Advisor
from app.models.enums import UserRole
from pydantic import BaseModel, UUID4
from datetime import datetime
import logging
from functools import lru_cache
import time
from app.core.email import notification_queue

logger = logging.getLogger(__name__)

class DashboardStats(BaseModel):
    total_users: int
    total_clients: int
    total_advisors: int
    total_admins: int
    total_legalfirms: int
    active_users: int
    inactive_users: int
    users_last_7_days: int
    verified_advisors: int
    unverified_advisors: int

class UserDTO(BaseModel):
    id: UUID4
    email: str
    first_name: str
    last_name: str
    role: str
    is_active: bool
    legalfirm_id: Optional[UUID4]
    created_at: datetime
    updated_at: Optional[datetime]
    advisor_verified: Optional[bool] = None
    advisor_specialization: Optional[str] = None
    advisor_sra_number: Optional[str] = None
    advisor_status: Optional[str] = None

class AdvisorDTO(BaseModel):
    id: str
    user_id: str
    email: str
    first_name: str
    last_name: str
    is_active: bool
    specialization: Optional[str]
    bio: Optional[str]
    website: Optional[str]
    sra_number: Optional[str]
    status: Optional[str]
    is_verified: bool
    avg_rating: Optional[float]
    total_reviews: int
    created_at: datetime
    legal_firm: dict
    
class CaseDTO(BaseModel):
    id: UUID4
    title: Optional[str]
    description: Optional[str]
    status: str
    created_at: datetime
    updated_at: Optional[datetime]
    advisor_id: Optional[UUID4]
    advisor_name: Optional[str]

class ClientStatsDTO(BaseModel):
    total_cases: int
    cases_by_status: Dict[str, int]
    active_cases: int
    closed_cases: int
    cases_with_advisor: int
    cases_without_advisor: int
    avg_resolution_days: Optional[float]

class ClientDTO(BaseModel):
    id: UUID4
    email: str
    first_name: str
    last_name: str
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime]
    stats: ClientStatsDTO

class ClientDetailDTO(BaseModel):
    client: ClientDTO
    cases: List[CaseDTO]
    pagination: Optional[dict] = None

class AdminService:
    def __init__(
        self,
        user_repo: UserRepository,
        advisor_repo: AdvisorRepository,
        legalfirm_repo: LegalfirmRepository,
        client_repo: ClientRepository
    ):
        self.user_repo = user_repo
        self.advisor_repo = advisor_repo
        self.legalfirm_repo = legalfirm_repo
        self.client_repo = client_repo
        self._dashboard_cache = None
        self._dashboard_cache_time = 0
        self._cache_ttl = 900  # 15 minutes in seconds
        
    def list_clients(
        self,
        has_active_cases: Optional[bool] = None,
        has_advisor: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[ClientDTO]:
        data = self.client_repo.get_clients_with_case_stats(
            has_active_cases=has_active_cases,
            has_advisor=has_advisor,
            limit=limit,
            offset=offset,
        )
        return [
            ClientDTO(
                id=item["client"].id,
                email=item["client"].email,
                first_name=item["client"].first_name,
                last_name=item["client"].last_name,
                is_active=item["client"].is_active,
                created_at=item["client"].created_at,
                updated_at=item["client"].updated_at,
                stats=ClientStatsDTO(**item["stats"]),
            )
            for item in data
        ]

    def get_client_detail(self, client_id: UUID4, limit: int = 20, offset: int = 0) -> Optional[ClientDetailDTO]:
        data = self.client_repo.get_client_by_id_with_cases(client_id, limit=limit, offset=offset)
        if not data:
            return None

        client = data["client"]
        cases = data["cases"]
        stats = data["stats"]
        pagination = data["pagination"]

        case_dtos = [
            CaseDTO(
                id=c.id,
                title=c.title,
                description=c.description,
                status=c.status,
                created_at=c.created_at,
                updated_at=c.updated_at,
                advisor_id=c.advisor_id,
                advisor_name=f"{c.advisor.first_name} {c.advisor.last_name}"
                if c.advisor
                else None,
            )
            for c in cases
        ]

        client_dto = ClientDTO(
            id=client.id,
            email=client.email,
            first_name=client.first_name,
            last_name=client.last_name,
            is_active=client.is_active,
            created_at=client.created_at,
            updated_at=client.updated_at,
            stats=ClientStatsDTO(**stats),
        )

        return ClientDetailDTO(client=client_dto, cases=case_dtos, pagination=pagination)

    def get_clients_needing_advisors(self, limit: int = 100) -> List[Dict]:
        data = self.client_repo.get_clients_without_advisor(limit)
        return [
            {
                "client_id": str(d["client"].id),
                "email": d["client"].email,
                "first_name": d["client"].first_name,
                "last_name": d["client"].last_name,
                "unassigned_cases_count": d["unassigned_cases_count"],
            }
            for d in data
        ]

        
    def get_dashboard_stats(self) -> DashboardStats:
        """Calculate and return dashboard statistics with caching and optimized queries"""
        current_time = time.time()
        
        # Check if cache is valid
        if (self._dashboard_cache is not None and 
            current_time - self._dashboard_cache_time < self._cache_ttl):
            return self._dashboard_cache
            
        from sqlmodel import text
        from datetime import datetime, timedelta
        
        # Single optimized query to get all counts at once
        seven_days_ago = datetime.now() - timedelta(days=7)
        
        query = text("""
            SELECT 
                COUNT(*) as total_users,
                COUNT(CASE WHEN role = 'CLIENT' THEN 1 END) as total_clients,
                COUNT(CASE WHEN role = 'ADMIN' THEN 1 END) as total_admins,
                COUNT(CASE WHEN is_active = true THEN 1 END) as active_users,
                COUNT(CASE WHEN is_active = false THEN 1 END) as inactive_users,
                COUNT(CASE WHEN created_at >= :seven_days_ago THEN 1 END) as users_last_7_days
            FROM users
        """)
        
        user_stats = self.user_repo.session.exec(query, {"seven_days_ago": seven_days_ago}).first()
        
        # Separate queries for advisors and legal firms (different tables)
        advisor_query = text("""
            SELECT 
                COUNT(*) as total_advisors,
                COUNT(CASE WHEN is_verified = true THEN 1 END) as verified_advisors,
                COUNT(CASE WHEN is_verified = false THEN 1 END) as unverified_advisors
            FROM advisors
        """)
        
        advisor_stats = self.advisor_repo.session.exec(advisor_query).first()
        
        legalfirm_count = self.legalfirm_repo.count_all()
        
        stats = DashboardStats(
            total_users=user_stats[0],
            total_clients=user_stats[1],
            total_advisors=advisor_stats[0],
            total_admins=user_stats[2],
            total_legalfirms=legalfirm_count,
            active_users=user_stats[3],
            inactive_users=user_stats[4],
            users_last_7_days=user_stats[5],
            verified_advisors=advisor_stats[1],
            unverified_advisors=advisor_stats[2]
        )
        
        # Cache the result
        self._dashboard_cache = stats
        self._dashboard_cache_time = current_time
        
        return stats

    def list_users(
        self,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[UserDTO]:
        """Get users with filters and convert to DTOs"""
        users = self.user_repo.get_users_with_filters(
            role=role,
            is_active=is_active,
            limit=limit,
            offset=offset,
            include_advisor_profile=(role == UserRole.ADVISOR)
        )

        return [self._user_to_dto(user) for user in users]

    def get_user_by_id(self, user_id: UUID4) -> Optional[UserDTO]:
        """Get single user by ID"""
        user = self.user_repo.get_by_id(user_id, include_advisor_profile=True)
        return self._user_to_dto(user) if user else None

    def update_user(
        self,
        user_id: UUID4,
        admin_email: str,
        is_active: Optional[bool] = None,
        role: Optional[UserRole] = None,
        legalfirm_id: Optional[UUID4] = None
    ) -> Optional[UserDTO]:
        """Update user details with logging"""
        user = self.user_repo.get_by_id(user_id)
        if not user:
            return None

        if is_active is not None:
            user.is_active = is_active
            logger.info(f"Admin {admin_email} updated user {user.email} active status to {is_active}")

        if role is not None:
            user.role = role
            logger.info(f"Admin {admin_email} updated user {user.email} role to {role.value}")

        if legalfirm_id is not None:
            user.legalfirm_id = legalfirm_id
            logger.info(f"Admin {admin_email} updated user {user.email} legalfirm_id to {legalfirm_id}")

        updated_user = self.user_repo.update_user(user)
        return self._user_to_dto(updated_user)

    def list_advisors(
        self,
        is_verified: Optional[bool] = None,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AdvisorDTO]:
        """Get advisors with filters and convert to DTOs"""
        advisors = self.advisor_repo.get_advisors_with_filters(
            is_verified=is_verified,
            status=status,
            limit=limit,
            offset=offset
        )

        return [self._advisor_to_dto(advisor) for advisor in advisors]

    async def update_advisor(
        self,
        advisor_id: UUID4,
        admin_email: str,
        is_verified: Optional[bool] = None,
        status: Optional[str] = None
    ) -> Optional[dict]:
        """Update advisor details with logging and email notifications"""
        advisor = self.advisor_repo.get_by_id(advisor_id)
        if not advisor:
            return None

        # Track changes for email notifications
        original_is_verified = advisor.is_verified
        send_approval_email = False
        send_rejection_email = False

        if is_verified is not None:
            advisor.is_verified = is_verified
            logger.info(f"Admin {admin_email} updated advisor {advisor.user.email} verification to {is_verified}")
            
            # Determine if we need to send email notifications
            if is_verified and not original_is_verified:
                send_approval_email = True
            elif not is_verified and original_is_verified:
                send_rejection_email = True

        if status is not None:
            advisor.status = status
            logger.info(f"Admin {admin_email} updated advisor {advisor.user.email} status to {status}")

        updated_advisor = self.advisor_repo.update_advisor(advisor)

        # Send email notifications asynchronously
        try:
            # Start notification queue if not running
            if not notification_queue.is_running:
                await notification_queue.start()
                
            if send_approval_email:
                await notification_queue.send_advisor_verification_approved(
                    user=updated_advisor.user,
                    advisor=updated_advisor
                )
                logger.info(f"Approval email queued for advisor: {updated_advisor.user.email}")
                
            elif send_rejection_email:
                await notification_queue.send_advisor_verification_rejected(
                    user=updated_advisor.user,
                    advisor=updated_advisor,
                    reason="Profile verification has been revoked by admin"
                )
                logger.info(f"Rejection email queued for advisor: {updated_advisor.user.email}")
                
        except Exception as e:
            logger.error(f"Failed to queue email notification for advisor {updated_advisor.user.email}: {str(e)}")
            # Don't fail the update if email fails

        return {
            "id": str(updated_advisor.id),
            "is_verified": updated_advisor.is_verified,
            "status": updated_advisor.status,
            "updated_at": updated_advisor.updated_at,
            "message": "Advisor updated successfully",
            "email_sent": send_approval_email or send_rejection_email
        }

    def list_legalfirms(self) -> List[dict]:
        """Get all legal firms"""
        firms = self.legalfirm_repo.get_all_ordered()

        return [
            {
                "id": firm.id,
                "name": firm.name,
                "email": firm.email,
                "phone": firm.phone,
                "address": firm.address,
                "website": firm.website,
                "description": firm.description,
                "created_at": firm.created_at
            }
            for firm in firms
        ]

    def _user_to_dto(self, user: User) -> UserDTO:
        """Convert User model to DTO"""
        return UserDTO(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            role=user.role.value,
            is_active=user.is_active,
            legalfirm_id=user.legalfirm_id,
            created_at=user.created_at,
            updated_at=user.updated_at,
            advisor_verified=user.advisor_profile.is_verified if user.advisor_profile else None,
            advisor_specialization=user.advisor_profile.specialization if user.advisor_profile else None,
            advisor_sra_number=user.advisor_profile.sra_number if user.advisor_profile else None,
            advisor_status=user.advisor_profile.status if user.advisor_profile else None
        )

    def _advisor_to_dto(self, advisor: Advisor) -> AdvisorDTO:
        """Convert Advisor model to DTO"""
        return AdvisorDTO(
            id=str(advisor.id),
            user_id=str(advisor.user.id),
            email=advisor.user.email,
            first_name=advisor.user.first_name,
            last_name=advisor.user.last_name,
            is_active=advisor.user.is_active,
            specialization=advisor.specialization,
            bio=advisor.bio,
            website=advisor.website,
            sra_number=advisor.sra_number,
            status=advisor.status,
            is_verified=advisor.is_verified,
            avg_rating=float(advisor.avg_rating) if advisor.avg_rating else None,
            total_reviews=advisor.total_reviews,
            created_at=advisor.created_at,
            legal_firm={
                "id": str(advisor.user.legalfirm.id) if advisor.user.legalfirm else None,
                "name": advisor.user.legalfirm.name if advisor.user.legalfirm else None
            }
        )

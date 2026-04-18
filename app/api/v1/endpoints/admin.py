from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session
from typing import List, Optional
from app.database.repositories.client_repository import ClientRepository
from app.database.session import get_db
from app.database.repositories.user_repository import UserRepository
from app.database.repositories.advisor_repository import AdvisorRepository
from app.database.repositories.legalfirm_repository import LegalfirmRepository
from app.core.services.admin_service import AdminService, DashboardStats, UserDTO, AdvisorDTO, ClientDTO, ClientDetailDTO
from app.models.user import User
from app.models.enums import UserRole
from app.core.dependencies import require_admin
from pydantic import BaseModel, UUID4

router = APIRouter()

class UserUpdateRequest(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[UserRole] = None
    legalfirm_id: Optional[UUID4] = None

class AdvisorUpdateRequest(BaseModel):
    is_verified: Optional[bool] = None
    status: Optional[str] = None

def get_admin_service(session: Session = Depends(get_db)) -> AdminService:
    """Dependency to get admin service with repositories"""
    return AdminService(
        user_repo=UserRepository(session),
        advisor_repo=AdvisorRepository(session),
        legalfirm_repo=LegalfirmRepository(session),
        client_repo=ClientRepository(session)
    )

@router.get("/dashboard/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service)
):
    """Get dashboard statistics for admin"""
    return service.get_dashboard_stats()

@router.get("/users", response_model=List[UserDTO])
async def list_users(
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service),
    role: Optional[UserRole] = None,
    is_active: Optional[bool] = None,
    limit: int = 100,
    offset: int = 0
):
    """List all users with optional filters"""
    return service.list_users(
        role=role,
        is_active=is_active,
        limit=limit,
        offset=offset
    )

@router.get("/users/{user_id}", response_model=UserDTO)
async def get_user(
    user_id: UUID4,
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service)
):
    """Get specific user details"""
    user = service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.patch("/users/{user_id}", response_model=UserDTO)
async def update_user(
    user_id: UUID4,
    update_data: UserUpdateRequest,
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service)
):
    """Update user details"""
    user = service.update_user(
        user_id=user_id,
        admin_email=admin.email,
        is_active=update_data.is_active,
        role=update_data.role,
        legalfirm_id=update_data.legalfirm_id
    )
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.get("/legalfirms", response_model=List[dict])
async def list_legalfirms(
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service)
):
    """List all legal firms"""
    return service.list_legalfirms()

@router.get("/advisors", response_model=List[AdvisorDTO])
async def list_advisors(
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service),
    is_verified: Optional[bool] = None,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0
):
    """List all advisors with their details"""
    return service.list_advisors(
        is_verified=is_verified,
        status=status,
        limit=limit,
        offset=offset
    )

@router.patch("/advisors/{advisor_id}")
async def update_advisor(
    advisor_id: UUID4,
    update_data: AdvisorUpdateRequest,
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service)
):
    """Update advisor verification status and other details"""
    result = await service.update_advisor(
        advisor_id=advisor_id,
        admin_email=admin.email,
        is_verified=update_data.is_verified,
        status=update_data.status
    )
    if not result:
        raise HTTPException(status_code=404, detail="Advisor not found")
    return result

@router.get("/clients", response_model=List[ClientDTO])
async def list_clients(
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service),
    has_active_cases: Optional[bool] = None,
    has_advisor: Optional[bool] = None,
    limit: int = 100,
    offset: int = 0
):
    """List all clients with optional filters"""
    return service.list_clients(
        has_active_cases=has_active_cases,
        has_advisor=has_advisor,
        limit=limit,
        offset=offset
    )

@router.get("/clients/{client_id}", response_model=ClientDetailDTO)
async def get_client_detail(
    client_id: UUID4,
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service),
    limit: int = 20,
    offset: int = 0
):
    """Get detailed client information including paginated cases"""
    client = service.get_client_detail(client_id, limit=limit, offset=offset)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    return client

@router.get("/clients/needs-advisor", response_model=List[dict])
async def get_clients_needing_advisors(
    admin: User = Depends(require_admin),
    service: AdminService = Depends(get_admin_service),
    limit: int = 100
):
    """Get clients who have cases without assigned advisors"""
    return service.get_clients_needing_advisors(limit=limit)
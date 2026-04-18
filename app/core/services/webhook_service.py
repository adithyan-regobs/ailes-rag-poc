from typing import Dict, Any, Optional
from pydantic import BaseModel
from sqlmodel import Session
from app.database.repositories.user_repository import UserRepository
from app.database.repositories.webhook_repository import WebhookRepository
from app.database.repositories.case_repository import CaseRepository
from app.models.enums import UserRole
from app.models.case import Case
from app.core.errors import raise_api_error,ErrorCode
from clerk_backend_api import Clerk
from app.core.email import notification_queue
from app.core.services.chat_service import ChatService
import os
import logging
import time

logger = logging.getLogger(__name__)

class WebhookResponse(BaseModel):
    received: bool = True
    
class ClerkWebhookEvent(BaseModel):
    type: str
    data: Dict[str, Any]
    object: Optional[str] = None
    timestamp: Optional[int] = None
    
class WebhookMetadata(BaseModel):
    role: Optional[str] = None
    
class WebhookUserData(BaseModel):
    id: str
    first_name: Optional[str] = "Unknown"
    last_name: Optional[str] = "User"
    email_addresses: list = []
    unsafe_metadata: Optional[Dict[str, Any]] = {}
    public_metadata: Optional[Dict[str, Any]] = {}
    
class WebhookService:
    def __init__(self, user_repo: UserRepository, webhook_repo: WebhookRepository):
        self.user_repo = user_repo
        self.webhook_repo = webhook_repo
        self.clerk = Clerk(bearer_auth=os.getenv("CLERK_SECRET_KEY"))
        
    async def process_clerk_webhook(self, event: Dict[str, Any], db: Session) -> Dict[str, Any]:
        """Process Clerk webhook events"""
        event_type = event.get("type")
        logger.info(f"[WEBHOOK] Processing webhook event: {event_type}")
        logger.info(f"[WEBHOOK] Full event data: {event}")
        
        if event_type == "user.created":
            return await self._handle_user_created(event["data"], db)
        elif event_type == "user.updated":
            return await self._handle_user_updated(event["data"], db)
        elif event_type == "user.deleted":
            return await self._handle_user_deleted(event["data"], db)
        
        return {"received": True}
    
    async def clear_clerk_unsafe_metadata(self, user_id: str, fields: list):
        try:
            update_dict = {field: None for field in fields}
            self.clerk.users.update_metadata(
                user_id=user_id,
                unsafe_metadata=update_dict
            )
            logger.info(f"Cleared unsafe_metadata fields {fields} for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to clear Clerk unsafe_metadata: {str(e)}")
            
    async def _handle_user_created(self, user_data:Dict[str, Any], db: Session) -> Dict[str, Any]:
        """Handle user creation webhook"""
        start_time = time.time()
        user_id = user_data["id"]
        unsafe_metadata = user_data.get("unsafe_metadata", {})
        role = unsafe_metadata.get("role")
        
        logger.info(f"[WEBHOOK DEBUG] Processing user_created for {user_id}")
        logger.info(f"[WEBHOOK DEBUG] unsafe_metadata: {unsafe_metadata}")
        logger.info(f"[WEBHOOK DEBUG] role: {role}")
        
        if role:
            await self._update_clerk_metadata(user_id, role)

        email = self._extract_email(user_data, user_id)
        user_role = self._validate_role(role)

        existing_user = self.user_repo.get_user_by_clerk_id(user_id)
        if existing_user:
            logger.info(f"User {user_id} already exists, skipping creation")
            return {"received": True}

        db_start_time = time.time()
        
        # Extract advisor specific metadata
        sra_number = unsafe_metadata.get("sra_number")
        is_verified = bool(unsafe_metadata.get("is_verified", False)) # Ensure it's a boolean
        specialization = unsafe_metadata.get("specialization")
        bio = unsafe_metadata.get("bio")
        website = unsafe_metadata.get("website")

        # Extract legalfirm specific metadata
        firm_name = unsafe_metadata.get("firm_name")
        firm_domain = unsafe_metadata.get("firm_domain")
        firm_contact_email = unsafe_metadata.get("firm_contact_email")

        new_user = self.webhook_repo.create_user(
            clerk_id=user_id,
            email=email,
            first_name=user_data.get("first_name", "Unknown"),
            last_name=user_data.get("last_name", "User"),
            role=user_role,
            sra_number=sra_number,
            is_verified=is_verified,
            specialization=specialization,
            bio=bio,
            website=website,
            firm_name=firm_name,
            firm_domain=firm_domain,
            firm_contact_email=firm_contact_email,
            db=db
        )
        # After DB commit, clear unsafe_metadata fields from Clerk
        await self.clear_clerk_unsafe_metadata(user_id, [
            "sra_number", "is_verified", "specialization", "bio", "website",
            "firm_name", "firm_domain", "firm_contact_email"
        ])
        db_end_time = time.time()
        db_time = (db_end_time - db_start_time) * 1000  # Convert to milliseconds

        end_time = time.time()
        total_time = (end_time - start_time) * 1000  # Convert to milliseconds
        
        logger.info(f"Created new user: {new_user.email} with role {user_role.value}")
        logger.info(f"[TIMING] User creation - Total time: {total_time:.2f}ms, DB operation time: {db_time:.2f}ms")
        
        # Handle qualification and case creation for clients
        if user_role == UserRole.CLIENT:
            await self._handle_client_qualification(new_user, unsafe_metadata, db)
        
        # Send admin notification for new advisor signup
        if user_role == UserRole.ADVISOR:
            try:
                # Start notification queue if not running
                if not notification_queue.is_running:
                    await notification_queue.start()
                
                # Send admin notification
                await notification_queue.send_admin_signup_notification(
                    user=new_user,
                    advisor=getattr(new_user, 'advisor_profile', None),
                    legal_firm=getattr(new_user, 'legal_firm', None)
                )
                logger.info(f"Admin notification queued for advisor signup: {new_user.email}")
                
            except Exception as e:
                logger.error(f"Failed to queue admin notification for {new_user.email}: {str(e)}")
        
        return {"received": True}
    
    async def _handle_user_updated(self, user_data: Dict[str, Any], db: Session) -> Dict[str, Any]:
        """Handle user update webhook"""
        start_time = time.time()
        user_id = user_data["id"]
        
        user = self.user_repo.get_user_by_clerk_id(user_id)
        if not user:
            logger.warning(f"User {user_id} not found for update")
            return {"received": True}
        
        email = None
        email_addresses = user_data.get("email_addresses", [])
        for email_obj in email_addresses:
            if email_obj.get("email_address"):
                email = email_obj["email_address"]
                break
            
        db_start_time = time.time()
        self.webhook_repo.update_user(
            user=user,
            first_name=user_data.get("first_name"),
            last_name=user_data.get("last_name"),
            email=email,
            db=db
        )
        db_end_time = time.time()
        db_time = (db_end_time - db_start_time) * 1000  # Convert to milliseconds
        
        end_time = time.time()
        total_time = (end_time - start_time) * 1000  # Convert to milliseconds
        
        logger.info(f"Updated user {user_id}")
        logger.info(f"[TIMING] User update - Total time: {total_time:.2f}ms, DB operation time: {db_time:.2f}ms")
        return {"received": True}
    
    async def _handle_user_deleted(self, user_data: Dict[str, Any], db: Session) -> Dict[str, Any]:
        """Handle user deletion webhook"""
        user_id = user_data["id"]
        
        user = self.user_repo.get_user_by_clerk_id(user_id)
        if user:
            self.webhook_repo.soft_delete_user(user, db)
            logger.info(f"Soft deleted user {user_id}")
            return {"received": True}
        else:
            logger.warning(f"User {user_id} not found for deletion")
            return {"received": True}
        
    async def _update_clerk_metadata(self, user_id: str, role: str) -> None:
        """Update Clerk user metadata"""
        try:
            self.clerk.users.update_metadata(
                user_id=user_id,
                public_metadata={"role": role},
                unsafe_metadata={"role": None}
            )
            logger.info(f"Updated Clerk metadata for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to update Clerk metadata: {str(e)}")
            raise_api_error(ErrorCode.CLERK_UNAVAILABLE, { "user_id": user_id, "error": str(e)})
            
    def _extract_email(self, user_data: Dict[str, Any], user_id: str) -> str:
        """Extract primary email from user data"""
        email_addresses = user_data.get("email_addresses", [])
        for email in email_addresses:
            if email.get("email_address"):
                return email["email_address"]
            
        logger.error(f"No email found for user {user_id}")
        raise_api_error(ErrorCode.WEBHOOK_PROCESSING_FAILED, {
            "user_id": user_id,
            "reason": "No email found in webhook data"
        })
        return ""
        
    def _validate_role(self, role: Optional[str]) -> UserRole:
        """Validate and convert role string to UserRole enum"""
        role_str = (role or "client").lower()
        if role_str not in ["client", "advisor"]:
            logger.warning(f"Invalid role '{role_str}', defaulting to CLIENT")
            role_str = "client"
        
        return UserRole.CLIENT if role_str == "client" else UserRole.ADVISOR
    
    async def _handle_client_qualification(self, user, unsafe_metadata: Dict[str, Any], db: Session):
        """Handle qualification checking and case creation for new clients"""
        try:
            anonymous_thread_id = unsafe_metadata.get("anonymous_thread_id")
            is_qualified_raw = unsafe_metadata.get("is_qualified")
            
            # Convert is_qualified to boolean properly
            if isinstance(is_qualified_raw, bool):
                is_qualified = is_qualified_raw
            elif isinstance(is_qualified_raw, str):
                is_qualified = is_qualified_raw.lower() in ('true', '1', 'yes')
            else:
                is_qualified = bool(is_qualified_raw) if is_qualified_raw is not None else False
            
            logger.info(f"[WEBHOOK] Client qualification check for {user.email}")
            logger.info(f"[WEBHOOK] Thread ID: {anonymous_thread_id}, Qualified raw: {is_qualified_raw} -> {is_qualified}")
            logger.info(f"[WEBHOOK] Full unsafe_metadata: {unsafe_metadata}")
            
            if not anonymous_thread_id:
                logger.info(f"[WEBHOOK] No anonymous thread ID for {user.email}, skipping qualification")
                return
            
            logger.info(f"[WEBHOOK] Processing qualification for {user.email}: {is_qualified}")
            
            if is_qualified:
                # Create case for qualified client
                case_repo = CaseRepository(db)
                case_number = case_repo.get_next_case_number()
                
                case = Case(
                    case_number=case_number,
                    client_id=user.id,
                    status="open",
                    case_type="general",
                    title="Case from qualification",
                    description="Automatically created case from qualification process"
                )
                db.add(case)
                db.commit()
                
                logger.info(f"[WEBHOOK] Created case {case.id} for qualified client {user.email}")
                
                # Migrate anonymous chat to case
                try:
                    chat_service = ChatService(db)
                    migrated_count = await chat_service.migrate_anonymous_to_case(
                        anonymous_thread_id=anonymous_thread_id,
                        user_id=user.id,
                        user_role=user.role.value,
                        case_id=case.id
                    )
                    logger.info(f"[WEBHOOK] Migrated {migrated_count} messages to case {case.id}")
                except Exception as e:
                    logger.error(f"[WEBHOOK] Failed to migrate chat for {user.email}: {str(e)}")
            else:
                # Migrate to general chat for non-qualified clients
                try:
                    chat_service = ChatService(db)
                    migrated_count = await chat_service.migrate_anonymous_to_user(
                        anonymous_thread_id=anonymous_thread_id,
                        user_id=user.id,
                        user_role=user.role.value
                    )
                    logger.info(f"[WEBHOOK] Migrated {migrated_count} messages to general chat for {user.email}")
                except Exception as e:
                    logger.error(f"[WEBHOOK] Failed to migrate chat for {user.email}: {str(e)}")
            
            # Clean up unsafe metadata
            await self.clear_clerk_unsafe_metadata(user.clerk_id, [
                "anonymous_thread_id", "is_qualified"
            ])
            
        except Exception as e:
            logger.error(f"[WEBHOOK] Error handling client qualification for {user.email}: {str(e)}")
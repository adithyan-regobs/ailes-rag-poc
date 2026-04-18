import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Any
from sqlmodel import Session
from clerk_backend_api import Clerk
from app.database.repositories.user_repository import UserRepository
from app.database.repositories.webhook_repository import WebhookRepository
from app.models.user import User
from app.models.enums import UserRole
import os
import httpx

logger = logging.getLogger(__name__)

class UserSyncStats:
    def __init__(self):
        self.start_time = datetime.now()
        self.total_clerk_users = 0
        self.total_backend_users = 0
        self.created_users = 0
        self.updated_users = 0
        self.deleted_users = 0
        self.errors = 0
        self.sync_duration = 0
        self.last_sync_time = None

class UserSyncService:
    def __init__(self):
        self.clerk = Clerk(bearer_auth=os.getenv("CLERK_SECRET_KEY"))
        self.max_retries = 3
        self.retry_delay = 5  # seconds
        self.sync_stats = UserSyncStats()
        
    async def run_sync(self, db: Session) -> Dict[str, Any]:
        """Main sync function that orchestrates the entire sync process"""
        self.sync_stats = UserSyncStats()
        logger.info("Starting user data synchronization with Clerk")
        
        try:
            # Get repositories
            user_repo = UserRepository(db)
            webhook_repo = WebhookRepository()
            
            # Step 1: Get all users from Clerk
            clerk_users = await self._get_clerk_users_with_retry()
            self.sync_stats.total_clerk_users = len(clerk_users)
            logger.info(f"Retrieved {len(clerk_users)} users from Clerk")
            
            # Step 2: Get all users from backend DB
            backend_users = user_repo.get_users_with_filters(limit=10000)  # Get all users
            self.sync_stats.total_backend_users = len(backend_users)
            logger.info(f"Retrieved {len(backend_users)} users from backend DB")
            
            # Step 3: Create lookup dictionaries
            clerk_users_dict = {user['id']: user for user in clerk_users}
            backend_users_dict = {user.clerk_id: user for user in backend_users}
            
            # Step 4: Sync users from Clerk to Backend (create/update)
            await self._sync_clerk_to_backend(clerk_users_dict, backend_users_dict, webhook_repo, db)
            
            # Step 5: Skip deleted users handling to prevent accidental deletions
            # await self._handle_deleted_users(clerk_users_dict, backend_users_dict, webhook_repo, db)
            
            # Step 6: Calculate sync duration
            self.sync_stats.sync_duration = (datetime.now() - self.sync_stats.start_time).total_seconds()
            self.sync_stats.last_sync_time = datetime.now()
            
            # Step 7: Log final stats
            self._log_sync_results()
            
            return {
                "success": True,
                "stats": {
                    "total_clerk_users": self.sync_stats.total_clerk_users,
                    "total_backend_users": self.sync_stats.total_backend_users,
                    "created_users": self.sync_stats.created_users,
                    "updated_users": self.sync_stats.updated_users,
                    "deleted_users": self.sync_stats.deleted_users,
                    "errors": self.sync_stats.errors,
                    "sync_duration": self.sync_stats.sync_duration,
                    "last_sync_time": self.sync_stats.last_sync_time.isoformat()
                }
            }
            
        except Exception as e:
            logger.error(f"Critical error during user sync: {str(e)}")
            self.sync_stats.errors += 1
            return {
                "success": False,
                "error": str(e),
                "stats": {
                    "errors": self.sync_stats.errors,
                    "sync_duration": (datetime.now() - self.sync_stats.start_time).total_seconds()
                }
            }
    
    async def _get_clerk_users_with_retry(self) -> List[Dict[str, Any]]:
        """Get ALL users from Clerk with retry logic and proper pagination"""
        for attempt in range(self.max_retries):
            try:
                logger.info(f"Attempting to fetch users from Clerk (attempt {attempt + 1}/{self.max_retries})")
                
                all_users = []
                
                try:
                    logger.info("Fetching all users from Clerk using direct HTTP API with pagination")
                    
                    # Use direct HTTP requests for better control over pagination
                    clerk_api_key = os.getenv("CLERK_SECRET_KEY")
                    headers = {
                        "Authorization": f"Bearer {clerk_api_key}",
                        "Content-Type": "application/json"
                    }
                    
                    page_count = 0
                    offset = 0
                    limit = 500 # Maximum allowed by Clerk
                    
                    async with httpx.AsyncClient() as client:
                        while True:
                            page_count += 1
                            
                            # Make direct API call with pagination parameters
                            url = f"https://api.clerk.com/v1/users?limit={limit}&offset={offset}&order_by=-created_at"
                            logger.info(f"Fetching page {page_count} (offset={offset}, limit={limit})")
                            
                            response = await client.get(url, headers=headers)
                            response.raise_for_status()
                            
                            data = response.json()
                            users = data if isinstance(data, list) else data.get('data', [])
                            
                            if not users:
                                logger.info(f"Page {page_count}: No more users found")
                                break
                                
                            logger.info(f"Page {page_count}: Fetched {len(users)} users")
                            
                            # Convert API response to our format
                            for user in users:
                                user_dict = {
                                    'id': user['id'],
                                    'first_name': user.get('first_name', ''),
                                    'last_name': user.get('last_name', ''),
                                    'email_addresses': user.get('email_addresses', []),
                                    'created_at': user.get('created_at'),
                                    'updated_at': user.get('updated_at'),
                                    'public_metadata': user.get('public_metadata', {}),
                                    'unsafe_metadata': user.get('unsafe_metadata', {})
                                }
                                all_users.append(user_dict)
                            
                            # Check if we got fewer users than the limit (last page)
                            if len(users) < limit:
                                logger.info("Received fewer users than limit, this is the last page")
                                break
                            
                            # Move to next page
                            offset += limit
                            
                            # Safety check
                            if offset > 10000:  # Reasonable upper limit
                                logger.warning("Reached maximum offset limit, stopping pagination")
                                break
                    
                    logger.info(f"Completed pagination: {page_count} pages processed, {len(all_users)} total users fetched")
                    
                except Exception as e:
                    logger.error(f"Failed to fetch users from Clerk: {str(e)}")
                    raise
                    
                logger.info(f"Successfully fetched {len(all_users)} TOTAL users from Clerk")
                return all_users
                
            except Exception as e:
                logger.error(f"Attempt {attempt + 1} failed to fetch users from Clerk: {str(e)}")
                if attempt == self.max_retries - 1:
                    raise
                await asyncio.sleep(self.retry_delay)
        
        return []
    
    async def _sync_clerk_to_backend(self, clerk_users: Dict[str, Any], backend_users: Dict[str, User], webhook_repo: WebhookRepository, db: Session):
        """Sync users from Clerk to backend database"""
        logger.info("Starting Clerk to Backend sync")
        
        for clerk_id, clerk_user in clerk_users.items():
            try:
                backend_user = backend_users.get(clerk_id)
                
                if not backend_user:
                    # User exists in Clerk but not in backend - create
                    await self._create_backend_user(clerk_user, webhook_repo, db)
                    self.sync_stats.created_users += 1
                else:
                    # User exists in both - check for updates
                    if await self._needs_update(clerk_user, backend_user):
                        await self._update_backend_user(clerk_user, backend_user, webhook_repo, db)
                        self.sync_stats.updated_users += 1
                        
            except Exception as e:
                logger.error(f"Error syncing user {clerk_id}: {str(e)}")
                self.sync_stats.errors += 1
    
    async def _create_backend_user(self, clerk_user: Dict[str, Any], webhook_repo: WebhookRepository, db: Session):
        """Create a new user in backend database from Clerk data"""
        try:
            # Extract email
            email = self._extract_email_from_clerk_user(clerk_user)
            
            # Extract role from metadata
            role = self._extract_role_from_metadata(clerk_user)
            
            # Extract user data
            user_data = {
                'clerk_id': clerk_user['id'],
                'email': email,
                'first_name': clerk_user.get('first_name', 'Unknown'),
                'last_name': clerk_user.get('last_name', 'User'),
                'role': role
            }
            
            # Create user through webhook repository
            new_user = webhook_repo.create_user(
                clerk_id=user_data['clerk_id'],
                email=user_data['email'],
                first_name=user_data['first_name'],
                last_name=user_data['last_name'],
                role=user_data['role'],
                db=db
            )
            
            logger.info(f"Created backend user: {new_user.email} (Clerk ID: {clerk_user['id']})")
            
        except Exception as e:
            logger.error(f"Failed to create backend user for Clerk ID {clerk_user['id']}: {str(e)}")
            raise
    
    async def _update_backend_user(self, clerk_user: Dict[str, Any], backend_user: User, webhook_repo: WebhookRepository, db: Session):
        """Update existing backend user with Clerk data"""
        try:
            # Extract email
            email = self._extract_email_from_clerk_user(clerk_user)
            
            # Update user through webhook repository
            webhook_repo.update_user(
                user=backend_user,
                first_name=clerk_user.get('first_name'),
                last_name=clerk_user.get('last_name'),
                email=email,
                db=db
            )
            
            logger.info(f"Updated backend user: {backend_user.email} (Clerk ID: {clerk_user['id']})")
            
        except Exception as e:
            logger.error(f"Failed to update backend user for Clerk ID {clerk_user['id']}: {str(e)}")
            raise
    
    async def _handle_deleted_users(self, clerk_users: Dict[str, Any], backend_users: Dict[str, User], webhook_repo: WebhookRepository, db: Session):
        """Handle users that exist in backend but not in Clerk (deleted users)"""
        logger.info("Checking for deleted users")
        
        for clerk_id, backend_user in backend_users.items():
            if clerk_id not in clerk_users and backend_user.is_active:
                try:
                    # User exists in backend but not in Clerk - soft delete only if still active
                    webhook_repo.soft_delete_user(backend_user, db)
                    self.sync_stats.deleted_users += 1
                    logger.info(f"Soft deleted user: {backend_user.email} (Clerk ID: {clerk_id})")
                    
                except Exception as e:
                    logger.error(f"Failed to soft delete user {clerk_id}: {str(e)}")
                    self.sync_stats.errors += 1
    
    async def _needs_update(self, clerk_user: Dict[str, Any], backend_user: User) -> bool:
        """Check if backend user needs to be updated based on Clerk data"""
        try:
            # Extract email from Clerk user
            clerk_email = self._extract_email_from_clerk_user(clerk_user)
            
            # Compare key fields
            if (clerk_user.get('first_name') != backend_user.first_name or
                clerk_user.get('last_name') != backend_user.last_name or
                clerk_email != backend_user.email):
                return True
                
            return False
            
        except Exception as e:
            logger.error(f"Error checking if user needs update: {str(e)}")
            return False
    
    def _extract_email_from_clerk_user(self, clerk_user: Dict[str, Any]) -> str:
        """Extract primary email from Clerk user data"""
        email_addresses = clerk_user.get('email_addresses', [])
        for email in email_addresses:
            if email.get('email_address'):
                return email['email_address']
        raise ValueError(f"No email found for Clerk user {clerk_user['id']}")
    
    def _extract_role_from_metadata(self, clerk_user: Dict[str, Any]) -> UserRole:
        """Extract role from Clerk user metadata"""
        # Check public metadata first
        public_metadata = clerk_user.get('public_metadata', {})
        role = public_metadata.get('role')
        
        # Fallback to unsafe metadata if not in public
        if not role:
            unsafe_metadata = clerk_user.get('unsafe_metadata', {})
            role = unsafe_metadata.get('role')
        
        # Default to client if no role found
        if not role:
            role = 'client'
            
        return UserRole.CLIENT if role.lower() == 'client' else UserRole.ADVISOR
    
    def _log_sync_results(self):
        """Log comprehensive sync results"""
        logger.info("=== User Sync Results ===")
        logger.info(f"Sync Duration: {self.sync_stats.sync_duration:.2f} seconds")
        logger.info(f"Total Clerk Users: {self.sync_stats.total_clerk_users}")
        logger.info(f"Total Backend Users: {self.sync_stats.total_backend_users}")
        logger.info(f"Created Users: {self.sync_stats.created_users}")
        logger.info(f"Updated Users: {self.sync_stats.updated_users}")
        logger.info(f"Deleted Users: {self.sync_stats.deleted_users}")
        logger.info(f"Errors: {self.sync_stats.errors}")
        logger.info(f"Last Sync Time: {self.sync_stats.last_sync_time}")
        logger.info("=== End Sync Results ===")

# Global instance
user_sync_service = UserSyncService()
from sqlmodel import Session
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime
from fastapi import HTTPException
from app.models.case import Case
from app.models.case_comment import CaseComment
from app.models.user import User
from app.models.enums import UserRole
from app.db import comment_operations
from app.core.email.notification_queue import notification_queue
import asyncio
import uuid
import logging
from app.core.encryption import encrypt_field, decrypt_field

logger = logging.getLogger(__name__)


class CommentService:
    """Business logic for case comments"""
    
    @staticmethod
    def authorize_case_access(session: Session, user: User, case_id: uuid.UUID) -> Case:
        """Check if user has access to the case and return case info"""
        case = session.get(Case, case_id)
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        
        # Check if advisor is assigned
        if case.advisor_id is None:
            raise HTTPException(status_code=403, detail="No advisor assigned to this case yet")
        
        # Check if user is participant (client or assigned advisor)
        if user.id not in [case.client_id, case.advisor_id]:
            raise HTTPException(status_code=403, detail="Access denied. You are not a participant in this case")
        
        # Check if case allows comments (not completed/archived)
        if case.status in ["completed", "archived", "cancelled"]:
            raise HTTPException(status_code=403, detail="Comments are not allowed on completed cases")
        
        return case
    
    @staticmethod
    async def create_comment(
        session: Session,
        case_id: uuid.UUID,
        user: User,
        message_content: str,
        attachment_metadata: Optional[Dict[str, Any]] = None,
        parent_id: Optional[uuid.UUID] = None
    ) -> CaseComment:
        """Create a new comment with authorization"""
        
        # Validate message content
        if not message_content or len(message_content.strip()) == 0:
            raise HTTPException(status_code=400, detail="Message content cannot be empty")
        
        if len(message_content) > 10000:
            raise HTTPException(status_code=400, detail="Message content too long (max 10000 characters)")
        
        # Check authorization
        case = CommentService.authorize_case_access(session, user, case_id)
        
        if parent_id:
            parent_comment = comment_operations.get_comment_by_id(session, parent_id)
            if not parent_comment:
                raise HTTPException(status_code=404, detail="Parent comment not found")
            if parent_comment.case_id != case_id:
                raise HTTPException(status_code=403, detail="Parent comment does not belong to this case")
            if parent_comment.is_deleted:
                raise HTTPException(status_code=403, detail="Cannot reply to deleted comment")
        # Create comment
        comment = comment_operations.create_comment(
            session=session,
            case_id=case_id,
            sender_id=user.id,
            sender_role=user.role,
            message_content=await encrypt_field(message_content.strip()),
            attachment_metadata=attachment_metadata,
            parent_id=parent_id
        )
        
        logger.info(f"User {user.email} created comment on case {case.case_number}")
        
        # Send notification asynchronously
        asyncio.create_task(CommentService._send_comment_notification(
            session=session,
            comment=comment,
            case=case,
            sender=user
        ))
        
        return comment
    
    @staticmethod
    async def _send_comment_notification(
        session: Session,
        comment: CaseComment,
        case: Case,
        sender: User
    ):
        """Send email notification for new comment"""
        try:
            # Determine recipient based on sender role
            if sender.role == UserRole.CLIENT:
                # Sender is client, notify advisor
                if case.advisor_id:
                    recipient = session.get(User, case.advisor_id)
                    sender_type = "client"
                else:
                    logger.warning(f"No advisor assigned to case {case.case_number}, skipping notification")
                    return
            elif sender.role == UserRole.ADVISOR:
                # Sender is advisor, notify client
                recipient = session.get(User, case.client_id)
                sender_type = "advisor"
            else:
                logger.warning(f"Unexpected sender role {sender.role}, skipping notification")
                return
            
            if not recipient:
                logger.error(f"Could not find recipient for comment notification on case {case.case_number}")
                return
            
            # Send notification
            await notification_queue.send_comment_notification(
                recipient=recipient,
                sender=sender,
                case=case,
                comment_content=await decrypt_field(comment.message_content),
                sender_type=sender_type
            )
            
        except Exception as e:
            # Log error but don't raise - notification failure shouldn't prevent comment creation
            logger.error(f"Failed to send comment notification: {str(e)}")
    
    @staticmethod
    async def get_case_comments(
        session: Session,
        case_id: uuid.UUID,
        user: User,
        limit: int = 50,
        offset: int = 0,
        since: Optional[datetime] = None
    ) -> Tuple[List[Dict[str, Any]], int, bool]:
        """Get comments for a case with authorization and sender information"""
        
        # Check authorization
        CommentService.authorize_case_access(session, user, case_id)
        
        # Validate pagination
        if limit < 1 or limit > 100:
            raise HTTPException(status_code=400, detail="Limit must be between 1 and 100")
        
        if offset < 0:
            raise HTTPException(status_code=400, detail="Offset must be non-negative")
        
        # Get comments with sender information
        comments_with_users, total_count = comment_operations.get_comments_by_case(
            session=session,
            case_id=case_id,
            limit=limit,
            offset=offset,
            since=since
        )
        
        # Transform data to include sender information
        transformed_comments = []
        for comment, sender in comments_with_users:
            # Map sender_role to frontend sender type
            sender_type = 'client' if sender.role == UserRole.CLIENT else 'advisor'
            
            # Generate sender initials from first and last name
            sender_initials = f"{sender.first_name[0] if sender.first_name else ''}{sender.last_name[0] if sender.last_name else ''}".upper()
            
            # Create sender name
            sender_name = f"{sender.first_name} {sender.last_name}".strip()
            
            transformed_comment = {
                "id": str(comment.id),
                "case_id": str(comment.case_id),
                "message_content": await decrypt_field(comment.message_content),
                "sender": sender_type,
                "senderName": sender_name,
                "senderInitials": sender_initials,
                "first_name": sender.first_name,
                "last_name": sender.last_name,
                "sender_id": str(comment.sender_id),
                "sender_role": comment.sender_role,
                "attachment_metadata": comment.attachment_metadata,
                "is_edited": comment.is_edited,
                "edited_at": comment.edited_at,
                "created_at": comment.created_at,
                "updated_at": comment.updated_at,
                "is_deleted": comment.is_deleted,
                "parent_id": str(comment.parent_id) if comment.parent_id else None
            }
            transformed_comments.append(transformed_comment)
        
        # Check if there are more comments
        has_more = (offset + limit) < total_count
        
        return transformed_comments, total_count, has_more
    
    @staticmethod
    async def update_comment(
        session: Session,
        comment_id: uuid.UUID,
        user: User,
        message_content: str
    ) -> CaseComment:
        """Update a comment with authorization"""
        
        # Validate message content
        if not message_content or len(message_content.strip()) == 0:
            raise HTTPException(status_code=400, detail="Message content cannot be empty")
        
        if len(message_content) > 10000:
            raise HTTPException(status_code=400, detail="Message content too long (max 10000 characters)")
        
        # Get comment
        comment = comment_operations.get_comment_by_id(session, comment_id)
        if not comment:
            raise HTTPException(status_code=404, detail="Comment not found")
        
        # Check if user owns the comment
        if comment.sender_id != user.id:
            raise HTTPException(status_code=403, detail="You can only edit your own comments")
        
        # Check case access
        CommentService.authorize_case_access(session, user, comment.case_id)
        
        # Update comment
        updated_comment = comment_operations.update_comment(
            session=session,
            comment_id=comment_id,
            message_content=await encrypt_field(message_content.strip())
        )
        
        if not updated_comment:
            raise HTTPException(status_code=404, detail="Comment not found")
        
        logger.info(f"User {user.email} updated comment {comment_id}")
        return updated_comment
    
    @staticmethod
    async def delete_comment(
        session: Session,
        comment_id: uuid.UUID,
        user: User
    ) -> bool:
        """Delete a comment with authorization"""
        
        # Get comment
        comment = comment_operations.get_comment_by_id(session, comment_id)
        if not comment:
            raise HTTPException(status_code=404, detail="Comment not found")
        
        # Check if user owns the comment or is admin
        if comment.sender_id != user.id and user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="You can only delete your own comments")
        
        # Check case access
        CommentService.authorize_case_access(session, user, comment.case_id)
        
        # Delete comment
        success = comment_operations.soft_delete_comment(session, comment_id)
        if success:
            logger.info(f"User {user.email} deleted comment {comment_id}")
        
        return success
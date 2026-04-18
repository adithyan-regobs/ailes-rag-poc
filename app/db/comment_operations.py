from sqlmodel import Session, select
from typing import List, Optional, Dict, Any
from datetime import datetime
from app.models.case_comment import CaseComment
from app.models.user import User
from app.models.enums import UserRole
import uuid


def create_comment(
    session: Session,
    case_id: uuid.UUID,
    sender_id: uuid.UUID,
    sender_role: UserRole,
    message_content: str,
    attachment_metadata: Optional[Dict[str, Any]] = None,
    parent_id: Optional[uuid.UUID] = None
) -> CaseComment:
    """Create a new comment"""
    comment = CaseComment(
        case_id=case_id,
        sender_id=sender_id,
        sender_role=sender_role,
        message_content=message_content,
        attachment_metadata=attachment_metadata,
        parent_id=parent_id
    )
    
    session.add(comment)
    session.commit()
    session.refresh(comment)
    return comment


def get_comments_by_case(
    session: Session,
    case_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
    since: Optional[datetime] = None
) -> tuple[List[tuple[CaseComment, User]], int]:
    """Get comments for a case with pagination, including sender information"""
    
    # Base query with JOIN to get sender information
    query = select(CaseComment, User).join(
        User, CaseComment.sender_id == User.id
    ).where(
        CaseComment.case_id == case_id,
        CaseComment.is_deleted == False
    )
    
    # Add since filter if provided
    if since:
        query = query.where(CaseComment.created_at > since)
    
    # Count total - use the same filters for counting
    count_query = select(CaseComment).join(
        User, CaseComment.sender_id == User.id
    ).where(
        CaseComment.case_id == case_id,
        CaseComment.is_deleted == False
    )
    if since:
        count_query = count_query.where(CaseComment.created_at > since)
    
    total_count = len(session.exec(count_query).all())
    
    # Get paginated results ordered by creation time
    query = query.order_by(CaseComment.created_at.asc()).offset(offset).limit(limit)
    results = session.exec(query).all()
    
    # Convert results to list of tuples (comment, user)
    comments_with_users = [(comment, user) for comment, user in results]
    
    return comments_with_users, total_count


def get_comment_by_id(session: Session, comment_id: uuid.UUID) -> Optional[CaseComment]:
    """Get a specific comment by ID"""
    return session.get(CaseComment, comment_id)


def update_comment(
    session: Session,
    comment_id: uuid.UUID,
    message_content: str
) -> Optional[CaseComment]:
    """Update a comment's content"""
    comment = session.get(CaseComment, comment_id)
    if not comment or comment.is_deleted:
        return None
    
    comment.message_content = message_content
    comment.is_edited = True
    comment.edited_at = datetime.utcnow()
    comment.updated_at = datetime.utcnow()
    
    session.add(comment)
    session.commit()
    session.refresh(comment)
    return comment


def soft_delete_comment(session: Session, comment_id: uuid.UUID) -> bool:
    """Soft delete a comment"""
    comment = session.get(CaseComment, comment_id)
    if not comment or comment.is_deleted:
        return False
    
    comment.is_deleted = True
    comment.updated_at = datetime.utcnow()
    
    session.add(comment)
    session.commit()
    return True


def get_comment_with_sender(session: Session, comment_id: uuid.UUID) -> Optional[tuple[CaseComment, User]]:
    """Get comment with sender information"""
    comment = session.get(CaseComment, comment_id)
    if not comment or comment.is_deleted:
        return None
    
    sender = session.get(User, comment.sender_id)
    if not sender:
        return None
    
    return comment, sender
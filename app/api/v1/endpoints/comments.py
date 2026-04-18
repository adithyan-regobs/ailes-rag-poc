from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session
from app.database.session import get_db
from app.models.user import User
from app.core.dependencies import get_current_user
from app.core.services.comment_service import CommentService
from pydantic import UUID4
from typing import Optional, Dict, Any
from datetime import datetime
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/cases/{case_id}/comments")
async def create_comment(
    case_id: UUID4,
    message: str,
    attachment_metadata: Optional[Dict[str, Any]] = None,
    parent_id: Optional[UUID4] = None,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db)
):
    """Create a new comment for a case"""
    
    comment = await CommentService.create_comment(
        session=session,
        case_id=case_id,
        user=current_user,
        message_content=message,
        attachment_metadata=attachment_metadata,
        parent_id=parent_id
    )
    
    return {
        "message": "Comment created successfully",
        "comment_id": str(comment.id),
        "case_id": str(comment.case_id),
        "parent_id": str(comment.parent_id) if comment.parent_id else None,
        "created_at": comment.created_at
    }


@router.get("/cases/{case_id}/comments")
async def get_case_comments(
    case_id: UUID4,
    limit: int = 50,
    offset: int = 0,
    since: Optional[datetime] = None,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db)
):
    """Get comments for a case with pagination"""
    
    comments, total_count, has_more = await CommentService.get_case_comments(
        session=session,
        case_id=case_id,
        user=current_user,
        limit=limit,
        offset=offset,
        since=since
    )
    
    return {
        "comments": comments,
        "total_count": total_count,
        "has_more": has_more
    }


@router.put("/cases/{case_id}/comments/{comment_id}")
async def update_comment(
    case_id: UUID4,
    comment_id: UUID4,
    message: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db)
):
    """Update a comment"""
    
    updated_comment = await CommentService.update_comment(
        session=session,
        comment_id=comment_id,
        user=current_user,
        message_content=message
    )
    
    return {
        "message": "Comment updated successfully",
        "comment_id": str(updated_comment.id),
        "updated_at": updated_comment.updated_at
    }


@router.delete("/cases/{case_id}/comments/{comment_id}")
async def delete_comment(
    case_id: UUID4,
    comment_id: UUID4,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db)
):
    """Delete a comment"""
    
    success = await CommentService.delete_comment(
        session=session,
        comment_id=comment_id,
        user=current_user
    )
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to delete comment")
    
    return {"message": "Comment deleted successfully", "comment_id": str(comment_id)}
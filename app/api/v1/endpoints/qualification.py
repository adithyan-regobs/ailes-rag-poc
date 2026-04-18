from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from sqlmodel import Session, select
from app.database.session import get_db
from app.models.chat_message import ChatMessage
from app.core.encryption import decrypt_field
from pydantic import BaseModel
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

class QualificationStatusResponse(BaseModel):
    thread_id: str
    qualified: Optional[bool] = None
    last_message: Optional[str] = None

@router.get("/check/{thread_id}", response_model=QualificationStatusResponse)
async def check_qualification_status(
    thread_id: str,
    session: Session = Depends(get_db)
):
    """Check qualification status from chat messages"""
    try:
        # Get the last AI message
        last_ai_message = session.exec(
            select(ChatMessage).where(
                ChatMessage.thread_id == thread_id,
                ChatMessage.role == "assistant"
            ).order_by(ChatMessage.created_at.desc())
        ).first()
        
        qualified = None
        last_message = None
        
        if last_ai_message and last_ai_message.content:
            decrypted_content = await decrypt_field(last_ai_message.content)
            content = decrypted_content.upper() if decrypted_content else ""
            last_message = decrypted_content
            
            # More flexible qualification detection
            qualified_indicators = [
                "QUALIFIED: YES", "QUALIFIED YES", "YOU ARE QUALIFIED", 
                "YOU QUALIFY", "ELIGIBLE FOR", "ACCEPT YOUR CASE",
                "CAN HELP YOU", "SUITABLE FOR OUR SERVICES", "GOOD FIT"
            ]
            
            not_qualified_indicators = [
                "QUALIFIED: NO", "QUALIFIED NO", "NOT QUALIFIED", 
                "DO NOT QUALIFY", "CANNOT HELP", "NOT SUITABLE",
                "NOT A GOOD FIT", "OUTSIDE OUR SCOPE", "NOT ELIGIBLE"
            ]
            
            # Check for qualified indicators
            for indicator in qualified_indicators:
                if indicator in content:
                    qualified = True
                    break
            
            # Check for not qualified indicators (takes precedence)
            for indicator in not_qualified_indicators:
                if indicator in content:
                    qualified = False
                    break
        
        return QualificationStatusResponse(
            thread_id=thread_id,
            qualified=qualified,
            last_message=last_message
        )
        
    except Exception as e:
        logger.error(f"Error checking qualification status: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to check qualification status: {str(e)}"
        )
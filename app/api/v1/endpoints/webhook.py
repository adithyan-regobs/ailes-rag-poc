from fastapi import APIRouter, Request, HTTPException, Depends
from sqlmodel import Session
from app.database.session import get_db
from app.database.repositories.user_repository import UserRepository
from app.database.repositories.webhook_repository import WebhookRepository
from app.core.services.webhook_service import WebhookService, WebhookResponse
from app.core.errors import raise_api_error, ErrorCode
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/webhooks/clerk", tags=["webhooks"], response_model=WebhookResponse)
async def clerk_webhook(request: Request, db: Session = Depends(get_db)):
    """Handle Clerk webhook events with proper error handling"""
    logger.info(f"[WEBHOOK] ===== WEBHOOK ENDPOINT HIT =====")
    
    try:
        event = await request.json()
        user_repo = UserRepository(db)
        webhook_repo = WebhookRepository()
        webhook_service = WebhookService(user_repo,webhook_repo)
        
        result = await webhook_service.process_clerk_webhook(event, db)
        
        return WebhookResponse(**result)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected webhook error: {str(e)}")
        raise_api_error(ErrorCode.WEBHOOK_PROCESSING_FAILED, {
            "error": str(e)
        })
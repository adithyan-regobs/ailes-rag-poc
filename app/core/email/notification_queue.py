import asyncio
import logging
from typing import Optional
from datetime import datetime
from dataclasses import dataclass
from app.models.user import User
from app.models.advisor import Advisor
from app.models.legalfirm import Legalfirm
from app.config.settings import settings
from .smtp_service import SMTPService
from .templates import template_service

logger = logging.getLogger(__name__)

@dataclass
class EmailNotification:
    to_email: str
    subject: str
    html_body: str
    text_body: Optional[str] = None
    priority: int = 1
    created_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()

class NotificationQueue:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.smtp_service = SMTPService()
        self.is_running = False

    async def start(self):
        """Start the notification queue worker"""
        if not self.is_running:
            self.is_running = True
            asyncio.create_task(self._worker())
            logger.info("Notification queue worker started")

    async def stop(self):
        """Stop the notification queue worker"""
        self.is_running = False
        logger.info("Notification queue worker stopped")

    async def _worker(self):
        """Background worker to process email notifications"""
        while self.is_running:
            try:
                notification = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                logger.info(f"Processing notification: {notification.subject}")
                success = await asyncio.get_event_loop().run_in_executor(
                    None,
                    self.smtp_service.send_email,
                    notification.to_email,
                    notification.subject,
                    notification.html_body,
                    notification.text_body
                )
                if success:
                    logger.info(f"Email sent successfully to {notification.to_email}")
                else:
                    logger.error(f"Failed to send email to {notification.to_email}")

                self.queue.task_done()
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Failed to process email notification worker: {str(e)}")

    async def add_notification(self, notification: EmailNotification):
        """Add a notification to the queue"""
        await self.queue.put(notification)
        logger.info(f"Email notification queued: {notification.subject}")
        
        # Ensure worker is processing immediately
        if not self.is_running:
            logger.warning("Notification queue worker is not running, attempting to start")
            await self.start()

    async def send_admin_signup_notification(self, user: User, advisor: Optional[Advisor] = None, legal_firm: Optional[Legalfirm] = None):
        """Queue admin signup notification"""
        try:
            if not settings.ADMIN_EMAIL or not settings.SMTP_PASSWORD:
                logger.warning("Email configuration incomplete (missing ADMIN_EMAIL or SMTP_PASSWORD), skipping notification")
                return

            email_data = template_service.render_admin_signup_notification(user, advisor, legal_firm)
            notification = EmailNotification(
                to_email=settings.ADMIN_EMAIL,
                subject=email_data['subject'],
                html_body=email_data['html_body'],
                text_body=email_data['text_body'],
                priority=1
            )
            await self.add_notification(notification)
            logger.info(f"Admin signup notification queued: {user.email}")
        except Exception as e:
            logger.error(f"Failed to queue admin signup notification: {str(e)}")

    async def send_advisor_verification_approved(self, user: User, advisor: Optional[Advisor] = None):
        """Queue advisor verification approval notification"""
        try:
            if not settings.SMTP_PASSWORD:
                logger.warning("Email configuration incomplete (missing SMTP_PASSWORD), skipping notification")
                return
                
            email_data = template_service.render_advisor_verification_approved(user, advisor)
            
            notification = EmailNotification(
                to_email=user.email,
                subject=email_data['subject'],
                html_body=email_data['html_body'],
                text_body=email_data['text_body'],
                priority=1  # High priority for approval notifications
            )
            
            await self.add_notification(notification)
            logger.info(f"Advisor approval notification queued for: {user.email}")
            
        except Exception as e:
            logger.error(f"Failed to queue advisor approval notification: {str(e)}")

    async def send_advisor_verification_rejected(self, user: User, advisor: Optional[Advisor] = None, reason: str = ""):
        """Queue advisor verification rejection notification"""
        try:
            if not settings.SMTP_PASSWORD:
                logger.warning("Email configuration incomplete (missing SMTP_PASSWORD), skipping notification")
                return
                
            email_data = template_service.render_advisor_verification_rejected(user, advisor, reason)
            
            notification = EmailNotification(
                to_email=user.email,
                subject=email_data['subject'],
                html_body=email_data['html_body'],
                text_body=email_data['text_body'],
                priority=1  # High priority for rejection notifications
            )
            
            await self.add_notification(notification)
            logger.info(f"Advisor rejection notification queued for: {user.email}")
            
        except Exception as e:
            logger.error(f"Failed to queue advisor rejection notification: {str(e)}")

    async def send_advisor_selected_notification(self, advisor: User, client: User, case, assignment_date: str):
        """Queue advisor selection notification"""
        try:
            if not settings.SMTP_PASSWORD:
                logger.warning("Email configuration incomplete (missing SMTP_PASSWORD), skipping notification")
                return
                
            email_data = template_service.render_advisor_selected_notification(advisor, client, case, assignment_date)
            
            notification = EmailNotification(
                to_email=advisor.email,
                subject=email_data['subject'],
                html_body=email_data['html_body'],
                text_body=email_data['text_body'],
                priority=1  # High priority for selection notifications
            )
            
            await self.add_notification(notification)
            logger.info(f"Advisor selection notification queued for: {advisor.email}")
            
        except Exception as e:
            logger.error(f"Failed to queue advisor selection notification: {str(e)}")

    async def send_comment_notification(self, recipient: User, sender: User, case, comment_content: str, sender_type: str):
        """Queue comment notification"""
        try:
            if not settings.SMTP_PASSWORD:
                logger.warning("Email configuration incomplete (missing SMTP_PASSWORD), skipping notification")
                return
                
            email_data = template_service.render_comment_notification(
                recipient=recipient,
                sender=sender,
                case=case,
                comment_content=comment_content,
                sender_type=sender_type
            )
            
            notification = EmailNotification(
                to_email=recipient.email,
                subject=email_data['subject'],
                html_body=email_data['html_body'],
                text_body=email_data['text_body'],
                priority=2  # Medium priority for comment notifications
            )
            
            await self.add_notification(notification)
            logger.info(f"Comment notification queued for: {recipient.email}")
            
        except Exception as e:
            logger.error(f"Failed to queue comment notification: {str(e)}")
            
notification_queue = NotificationQueue()
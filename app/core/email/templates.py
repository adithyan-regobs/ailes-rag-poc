from jinja2 import Environment, FileSystemLoader, select_autoescape
from typing import Dict, Any, Optional
from datetime import datetime
from pathlib import Path
import logging
from app.models.user import User
from app.models.advisor import Advisor
from app.models.legalfirm import Legalfirm

logger = logging.getLogger(__name__)

class EmailTemplateService:
    def __init__(self):
        template_dir = Path(__file__).parent / "templates"
        template_dir.mkdir(exist_ok=True)

        self.env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )

    def render_admin_signup_notification(
        self, 
        user: User, 
        advisor: Optional[Advisor] = None, 
        legal_firm: Optional[Legalfirm] = None
    ) -> Dict[str, str]:
        """Render admin signup notification email"""
        try:
            html_template = self.env.get_template('admin_signup_notification.html')
            text_template = self.env.get_template('admin_signup_notification.txt')
            context = {
                "user": user,
                "advisor": advisor,
                'legal_firm': legal_firm,
                'signup_time': datetime.now().strftime("%B %d, %Y at %I:%M %p"),
                'admin_panel_url':'https://winuyar-ailes-frontend-dev.vercel.app/admin/advisors',
            }

            return {
                'subject': 'New Advisor Signup Notification',
                'html_body': html_template.render(context),
                'text_body': text_template.render(context)
            }

        except Exception as e:
            logger.error(f"Failed to render admin signup notification email: {str(e)}")
            raise


    def render_advisor_verification_approved(self, user: User, advisor: Optional[Advisor] = None) -> Dict[str, str]:
        """Render advisor verification approval email"""
        try:
            html_template = self.env.get_template('advisor_approved.html')
            text_template = self.env.get_template('advisor_approved.txt')
            
            context = {
                "user": user,
                "advisor": advisor,
                "login_url": "https://winuyar-ailes-frontend-dev.vercel.app/advisor/login",  # Replace with actual URL
                "support_email": "support@winuyar-ailes.com"  # Replace with actual support email
            }
            
            return {
                'subject': 'Your Advisor Profile Has Been Approved',
                'html_body': html_template.render(context),
                'text_body': text_template.render(context)
            }
            
        except Exception as e:
            logger.error(f"Failed to render advisor approval email: {str(e)}")
            raise

    def render_advisor_verification_rejected(self, user: User, advisor: Optional[Advisor] = None, reason: str = "") -> Dict[str, str]:
        """Render advisor verification rejection email"""
        try:
            html_template = self.env.get_template('advisor_rejected.html')
            text_template = self.env.get_template('advisor_rejected.txt')
            
            context = {
                "user": user,
                "advisor": advisor,
                "reason": reason,
                "login_url": "https://winuyar-ailes-frontend-dev.vercel.app/advisor/login",  # Replace with actual URL
                "support_email": "support@winuyar-ailes.com"  # Replace with actual support email
            }
            
            return {
                'subject': 'Your Advisor Profile Requires Additional Information',
                'html_body': html_template.render(context),
                'text_body': text_template.render(context)
            }
            
        except Exception as e:
            logger.error(f"Failed to render advisor rejection email: {str(e)}")
            raise

    def render_advisor_selected_notification(self, advisor: User, client: User, case, assignment_date: str) -> Dict[str, str]:
        """Render advisor selection notification email"""
        try:
            html_template = self.env.get_template('advisor_selected.html')
            text_template = self.env.get_template('advisor_selected.txt')
            
            context = {
                "advisor": advisor,
                "client": client,
                "case": case,
                "assignment_date": assignment_date,
                "login_url": "https://winuyar-ailes-frontend-dev.vercel.app/advisor/login",
                "support_email": "support@winuyar-ailes.com"
            }
            
            return {
                'subject': 'You have been selected as an advisor',
                'html_body': html_template.render(context),
                'text_body': text_template.render(context)
            }
            
        except Exception as e:
            logger.error(f"Failed to render advisor selection notification email: {str(e)}")
            raise

    def render_comment_notification(
        self, 
        recipient: User, 
        sender: User, 
        case,
        comment_content: str,
        sender_type: str
    ) -> Dict[str, str]:
        """Render comment notification email"""
        try:
            html_template = self.env.get_template('comment_notification.html')
            text_template = self.env.get_template('comment_notification.txt')
            
            # Create message preview (first 150 characters)
            message_preview = comment_content[:150] if len(comment_content) > 150 else comment_content
            
            # Create conversation page URL for both clients and advisors
            conversation_url = f"https://winuyar-ailes-frontend-dev.vercel.app/casepage?case={case.id}&tab=conversation"
            
            context = {
                "recipient_name": f"{recipient.first_name} {recipient.last_name}",
                "sender_name": f"{sender.first_name} {sender.last_name}",
                "sender_type": sender_type,
                "case": case,
                "message_preview": message_preview,
                "message_date": datetime.now().strftime("%B %d, %Y at %I:%M %p"),
                "conversation_url": conversation_url,
                "support_email": "support@winuyar-ailes.com"
            }
            
            return {
                'subject': f'New message from your {sender_type.title()} in Case #{case.case_number}',
                'html_body': html_template.render(context),
                'text_body': text_template.render(context)
            }
            
        except Exception as e:
            logger.error(f"Failed to render comment notification email: {str(e)}")
            raise

template_service = EmailTemplateService()
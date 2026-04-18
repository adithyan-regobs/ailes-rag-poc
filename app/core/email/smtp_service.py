import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.config.settings import settings

logger = logging.getLogger(__name__)

class SMTPService:
    def __init__(self):
        self.smtp_host = settings.SMTP_HOST
        self.smtp_port = settings.SMTP_PORT
        self.smtp_email = settings.SMTP_EMAIL
        self.smtp_password = settings.SMTP_PASSWORD
        
        # Log configuration status
        if not self.smtp_email or not self.smtp_password:
            logger.warning("SMTP email configuration is incomplete - email notifications will not work")
        else:
            logger.info(f"SMTP service initialized with email: {self.smtp_email}")

    def send_email(self, to_email: str, subject: str, html_body: str, text_body: str = None) -> bool:
        try:
            if not self.smtp_email or not self.smtp_password:
                logger.warning("SMTP not configured, skipping email send")
                return False
                
            msg = MIMEMultipart("alternative")
            msg['From'] = self.smtp_email
            msg['To'] = to_email
            msg['Subject'] = subject

            if text_body:
                msg.attach(MIMEText(text_body, "plain"))
            
            msg.attach(MIMEText(html_body, "html"))

            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_email, self.smtp_password)
                server.send_message(msg)
            
            logger.info(f"Email sent successfully to {to_email}")
            return True
        
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {str(e)}")
            return False
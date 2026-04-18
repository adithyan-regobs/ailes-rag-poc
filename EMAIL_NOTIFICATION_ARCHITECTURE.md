# Email Notification System Architecture

## Overview

The Winuyar Ailes backend implements an asynchronous email notification system designed to handle various types of notifications including admin alerts, advisor status updates, and comment notifications. The system uses a queue-based architecture to ensure reliable, non-blocking email delivery.

## Architecture Components

### 1. Core Components

```
app/core/email/
├── notification_queue.py    # Async queue manager
├── smtp_service.py         # SMTP email sender
├── templates.py            # Email template renderer
└── templates/              # Email HTML/text templates
    ├── admin_signup_notification.html/txt
    ├── advisor_approved.html/txt
    ├── advisor_rejected.html/txt
    ├── advisor_selected.html/txt
    └── comment_notification.html/txt
```

### 2. System Architecture Flow

```mermaid
graph TD
    A[User Action] --> B[Service Layer]
    B --> C[Create Notification Task]
    C --> D[Notification Queue]
    D --> E[Background Worker]
    E --> F[Template Service]
    F --> G[SMTP Service]
    G --> H[Email Sent]
    
    E -->|Error| I[Error Logging]
    G -->|Failure| I
```

## Key Components Explained

### 1. Notification Queue (`notification_queue.py`)

The `NotificationQueue` class manages asynchronous email processing:

- **Queue Management**: Uses Python's `asyncio.Queue()` for task management
- **Background Worker**: Runs continuously to process queued emails
- **Priority System**: Supports different priority levels (1=high, 2=medium)
- **Error Handling**: Logs failures without disrupting the queue

```python
class NotificationQueue:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.smtp_service = SMTPService()
        self.is_running = False
```

### 2. SMTP Service (`smtp_service.py`)

Handles the actual email sending via SMTP:

- Connects to SMTP server (Gmail by default)
- Supports both HTML and plain text emails
- Handles authentication and connection errors
- Configurable via environment variables

### 3. Template Service (`templates.py`)

Uses Jinja2 templating engine to render emails:

- Loads templates from the `templates/` directory
- Auto-escapes HTML for security
- Provides context data to templates
- Returns both HTML and text versions

```python
class EmailTemplateService:
    def __init__(self):
        self.env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )
```

## Email Types and Triggers

### 1. Admin Notifications

**Trigger**: New advisor signup
```python
await notification_queue.send_admin_signup_notification(user, advisor, legal_firm)
```
- Notifies admin of new advisor registrations
- Includes advisor details and signup time
- Links to admin panel for review

### 2. Advisor Status Notifications

**Approval Email**
```python
await notification_queue.send_advisor_verification_approved(user, advisor)
```
- Sent when admin approves advisor profile
- Includes login link and welcome message

**Rejection Email**
```python
await notification_queue.send_advisor_verification_rejected(user, advisor, reason)
```
- Sent when admin rejects advisor profile
- Includes rejection reason and next steps

### 3. Advisor Selection Notification

**Trigger**: Client selects advisor for a case
```python
await notification_queue.send_advisor_selected_notification(advisor, client, case, assignment_date)
```
- Notifies advisor of new case assignment
- Includes case details and client information

### 4. Comment Notifications

**Trigger**: New comment posted on a case
```python
await notification_queue.send_comment_notification(recipient, sender, case, comment_content, sender_type)
```
- Sent to the other party in the conversation
- Client comments notify advisor, advisor comments notify client
- Includes message preview and login link

## Implementation Example: Comment Notifications

### 1. Comment Creation Flow

```python
# In comment_service.py
def create_comment(...):
    # Create comment in database
    comment = comment_operations.create_comment(...)
    
    # Send notification asynchronously
    asyncio.create_task(CommentService._send_comment_notification(
        session=session,
        comment=comment,
        case=case,
        sender=user
    ))
    
    return comment
```

### 2. Notification Logic

```python
async def _send_comment_notification(...):
    # Determine recipient based on sender
    if sender.role == UserRole.CLIENT:
        recipient = session.get(User, case.advisor_id)
        sender_type = "client"
    elif sender.role == UserRole.ADVISOR:
        recipient = session.get(User, case.client_id)
        sender_type = "advisor"
    
    # Queue the notification
    await notification_queue.send_comment_notification(
        recipient=recipient,
        sender=sender,
        case=case,
        comment_content=comment.message_content,
        sender_type=sender_type
    )
```

### 3. Email Template Context

The comment notification template receives:
- `recipient_name`: Full name of email recipient
- `sender_name`: Full name of comment sender
- `sender_type`: "client" or "advisor"
- `case`: Case object with case_number and title
- `message_preview`: First 150 characters of comment
- `message_date`: Formatted timestamp
- `login_url`: Role-specific login URL
- `support_email`: Support contact

## Configuration

### Environment Variables

```bash
# SMTP Configuration
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_FROM_EMAIL=noreply@winuyar-ailes.com
SMTP_FROM_NAME=Winuyar Ailes

# Admin Configuration
ADMIN_EMAIL=admin@winuyar-ailes.com
```

### Security Considerations

1. **Async Processing**: Emails are queued to prevent blocking main operations
2. **Error Isolation**: Email failures don't affect core functionality
3. **No Sensitive Data**: Full comment content isn't included in emails
4. **Authentication Check**: Only authorized users trigger notifications
5. **Rate Limiting**: Queue system naturally rate-limits email sending

## Error Handling

### Queue Level
- Catches and logs all exceptions in worker
- Continues processing other emails on failure
- Uses timeout to prevent hanging

### Service Level
- Validates email configuration before sending
- Logs detailed error messages for debugging
- Returns success/failure status

### Application Level
- Email failures don't raise exceptions to caller
- Operations complete even if notification fails
- All failures are logged for monitoring

## Testing

### Manual Testing
1. Create a comment as a client user
2. Verify advisor receives email notification
3. Create a comment as an advisor user
4. Verify client receives email notification

### Key Test Scenarios
- Missing SMTP configuration
- Invalid recipient email
- Network failures
- Template rendering errors
- Queue overflow conditions

## Monitoring and Debugging

### Log Messages
- Queue operations: `"Email notification queued: {subject}"`
- Successful sends: `"Email sent successfully to {email}"`
- Failures: `"Failed to send email to {email}"`
- Configuration issues: `"Email configuration incomplete..."`

### Common Issues
1. **No emails sending**: Check SMTP_PASSWORD environment variable
2. **Authentication failures**: Verify Gmail app password
3. **Template errors**: Check template file existence and syntax
4. **Queue not processing**: Ensure notification queue is started

## Future Enhancements

1. **Email Preferences**: User-configurable notification settings
2. **Batch Processing**: Group multiple notifications
3. **Retry Logic**: Automatic retry for failed emails
4. **Email Analytics**: Track open rates and engagement
5. **Template Versioning**: A/B testing for email templates
6. **Webhook Integration**: Support for email service providers
7. **Unsubscribe Links**: Compliance with email regulations
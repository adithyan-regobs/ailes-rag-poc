from sqlmodel import Session, select
from typing import List, Optional, Dict, Any
from app.models.form_e import FormESubmission, FormEHistory
from app.models.user import User
from app.models.case import Case
# No manual encryption needed - handled automatically by EncryptedJSONB TypeDecorator
from pydantic import UUID4
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class FormERepository:
    def __init__(self, session: Session):
        self.session = session

    async def get_by_case_id(self, case_id: UUID4) -> Optional[FormESubmission]:
        """Get current Form E submission by case ID"""
        logger.info(f"Retrieving Form E for case {case_id}")
        form_e = self.session.exec(
            select(FormESubmission).where(FormESubmission.case_id == case_id)
        ).first()
        
        if form_e:
            logger.info(f"Found Form E with ID: {form_e.id}")
            logger.info(f"Automatically decrypted values - general: {bool(form_e.general_information)}, financial: {bool(form_e.financial_details)}")
        else:
            logger.info(f"No Form E found for case {case_id}")
        
        return form_e

    async def create_form(self, case_id: UUID4, form_data: Dict[str, Any], user_id: UUID4) -> FormESubmission:
        """Create a new Form E submission"""
        logger.info(f"Creating Form E for case {case_id}, user {user_id}")
        logger.info(f"Form data keys: {list(form_data.keys())}")
        
        # Data will be automatically encrypted by EncryptedJSONB TypeDecorator
        general_data = form_data.get('general_information', {})
        financial_data = form_data.get('financial_details', {})
        other_data = form_data.get('other_information', {})
        outcome_data = form_data.get('sought_outcome', {})
        
        logger.info(f"Data to be automatically encrypted - general: {bool(general_data)}, financial: {bool(financial_data)}, other: {bool(other_data)}, outcome: {bool(outcome_data)}")
        
        form_e = FormESubmission(
            case_id=case_id,
            user_id=user_id,
            general_information=general_data,
            financial_details=financial_data,
            other_information=other_data,
            sought_outcome=outcome_data,
            submitted_at=datetime.utcnow(),
            created_at=datetime.utcnow()
        )
        
        self.session.add(form_e)
        self.session.commit()
        self.session.refresh(form_e)
        
        logger.info(f"Form E created with ID: {form_e.id}")
        logger.info(f"Stored values after commit - general: {form_e.general_information}, financial: {form_e.financial_details}")
        
        logger.info(f"Form E created successfully - data automatically encrypted by TypeDecorator")
        return form_e

    async def update_form(self, form_id: UUID4, form_data: Dict[str, Any], user_id: UUID4) -> FormESubmission:
        """Update existing Form E submission with new data"""
        logger.info(f"Updating Form E {form_id} for user {user_id}")
        form_e = self.session.get(FormESubmission, form_id)
        if not form_e:
            raise ValueError("Form E not found")
        
        # Data will be automatically encrypted by EncryptedJSONB TypeDecorator
        form_e.general_information = form_data.get('general_information', {})
        form_e.financial_details = form_data.get('financial_details', {})
        form_e.other_information = form_data.get('other_information', {})
        form_e.sought_outcome = form_data.get('sought_outcome', {})
        form_e.user_id = user_id
        form_e.submitted_at = datetime.utcnow()
        
        self.session.add(form_e)
        self.session.commit()
        self.session.refresh(form_e)
        
        logger.info(f"Form E {form_id} updated successfully")
        return form_e

    async def create_history_entry(
        self,
        form_e_id: UUID4,
        version: int,
        user_id: UUID4,
        snapshot: Dict[str, Any],
        submitted_at: datetime
    ) -> FormEHistory:
        """Create a history entry for previous Form E version"""
        logger.info(f"Creating history entry for Form E {form_e_id}, version {version}")
        
        # Data will be automatically encrypted by EncryptedJSONBNullable TypeDecorator
        history = FormEHistory(
            form_e_id=form_e_id,
            version=version,
            user_id=user_id,
            general_information=snapshot.get('general_information'),
            financial_details=snapshot.get('financial_details'),
            other_information=snapshot.get('other_information'),
            sought_outcome=snapshot.get('sought_outcome'),
            submitted_at=submitted_at
        )
        
        self.session.add(history)
        self.session.commit()
        self.session.refresh(history)
        logger.info(f"History entry created with ID: {history.id}")
        return history

    def get_next_version(self, form_e_id: UUID4) -> int:
        """Get the next version number for this form"""
        latest_version = self.session.exec(
            select(FormEHistory.version)
            .where(FormEHistory.form_e_id == form_e_id)
            .order_by(FormEHistory.version.desc())
        ).first()
        
        return (latest_version or 0) + 1

    async def get_history(self, case_id: UUID4) -> List[FormEHistory]:
        """Get history of Form E changes"""
        logger.info(f"Retrieving Form E history for case {case_id}")
        form_e = await self.get_by_case_id(case_id)
        if not form_e:
            logger.info(f"No Form E found for case {case_id}")
            return []
        
        history_entries = self.session.exec(
            select(FormEHistory)
            .where(FormEHistory.form_e_id == form_e.id)
            .order_by(FormEHistory.version.desc())
        ).all()
        
        # Data is automatically decrypted by EncryptedJSONBNullable TypeDecorator
        logger.info(f"Found {len(history_entries)} history entries")
        return history_entries

    async def get_history_with_users(self, case_id: UUID4) -> List[tuple[FormEHistory, User]]:
        """Get history with user information"""
        logger.info(f"Retrieving Form E history with users for case {case_id}")
        form_e = await self.get_by_case_id(case_id)
        if not form_e:
            return []
        
        history_with_users = self.session.exec(
            select(FormEHistory, User)
            .join(User, FormEHistory.user_id == User.id)
            .where(FormEHistory.form_e_id == form_e.id)
            .order_by(FormEHistory.version.desc())
        ).all()
        
        # Data is automatically decrypted by EncryptedJSONBNullable TypeDecorator
        logger.info(f"Found {len(history_with_users)} history entries with users")
        return history_with_users

    async def get_version(self, case_id: UUID4, version: int) -> Optional[FormEHistory]:
        """Get a specific version of Form E"""
        logger.info(f"Retrieving Form E version {version} for case {case_id}")
        form_e = await self.get_by_case_id(case_id)
        if not form_e:
            return None
        
        history = self.session.exec(
            select(FormEHistory)
            .where(
                FormEHistory.form_e_id == form_e.id,
                FormEHistory.version == version
            )
        ).first()
        
        # Data is automatically decrypted by EncryptedJSONBNullable TypeDecorator
        if history:
            logger.info(f"Found Form E version {version}")
        else:
            logger.info(f"No Form E version {version} found")
        
        return history

    def get_case_by_id(self, case_id: UUID4) -> Optional[Case]:
        """Get case by ID"""
        return self.session.get(Case, case_id)

    def get_user_by_id(self, user_id: UUID4) -> Optional[User]:
        """Get user by ID"""
        return self.session.get(User, user_id)

    def has_permission(self, case_id: UUID4, user_id: UUID4) -> bool:
        """Check if user has permission to access/edit Form E"""
        case = self.get_case_by_id(case_id)
        if not case:
            return False
        
        # User must be either the client or the assigned advisor
        return user_id in [case.client_id, case.advisor_id]
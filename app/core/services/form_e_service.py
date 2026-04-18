from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import UUID4
from fastapi import HTTPException
from app.models.user import User
from app.models.enums import UserRole
from app.database.repositories.form_e_repository import FormERepository
from app.core.services.form_e_schemas import (
    FormEResponse,
    FormEHistoryResponse,
    FormEHistoryEntry,
    FormEVersionResponse,
    GeneralInformationData,
    FinancialDetailsData,
    OtherInformationData,
    SoughtOutcomeData,
    SubmitFormERequest
)
import logging

logger = logging.getLogger(__name__)


class FormEService:
    def __init__(self, repository: FormERepository):
        self.repository = repository

    async def get_form_e(self, case_id: UUID4, user: User) -> Optional[FormEResponse]:
        """Get current Form E data for a case"""
        
        # Check permissions
        if not self.repository.has_permission(case_id, user.id):
            raise HTTPException(
                status_code=403, 
                detail="You don't have permission to access this Form E"
            )
        
        form_e = await self.repository.get_by_case_id(case_id)
        
        if not form_e:
            return None
        
        return self._convert_to_response(form_e)

    async def submit_form(
        self,
        case_id: UUID4,
        form_data: SubmitFormERequest,
        user: User
    ) -> FormEResponse:
        """Submit complete form data"""
        
        # Check permissions
        if not self.repository.has_permission(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to submit this Form E"
            )
        
        # Get existing form if any
        existing_form = await self.repository.get_by_case_id(case_id)
        
        # Convert form data to dict
        form_dict = {
            'general_information': form_data.general_information.dict(),
            'financial_details': form_data.financial_details.dict(),
            'other_information': form_data.other_information.dict(),
            'sought_outcome': form_data.sought_outcome.dict()
        }
        
        if existing_form:
            # Archive current version to history before updating
            next_version = self.repository.get_next_version(existing_form.id)
            await self.repository.create_history_entry(
                form_e_id=existing_form.id,
                version=next_version,
                user_id=existing_form.user_id,
                snapshot={
                    'general_information': existing_form.general_information,
                    'financial_details': existing_form.financial_details,
                    'other_information': existing_form.other_information,
                    'sought_outcome': existing_form.sought_outcome
                },
                submitted_at=existing_form.submitted_at
            )
            
            # Update existing form with new data
            updated_form = await self.repository.update_form(
                existing_form.id,
                form_dict,
                user.id
            )
        else:
            # Create new form
            updated_form = await self.repository.create_form(
                case_id,
                form_dict,
                user.id
            )
        
        # Send notification (if notification system exists)
        await self._notify_submission(case_id, user)
        
        logger.info(f"User {user.email} submitted Form E for case {case_id}")
        
        return self._convert_to_response(updated_form)

    async def get_history(self, case_id: UUID4, user: User) -> FormEHistoryResponse:
        """Get Form E change history"""
        
        # Check permissions
        if not self.repository.has_permission(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to view Form E history"
            )
        
        # Get current form to determine current version
        current_form = await self.repository.get_by_case_id(case_id)
        current_version = 0
        
        if current_form:
            # Current version is one more than the highest history version
            latest_history_version = self.repository.get_next_version(current_form.id) - 1
            current_version = latest_history_version + 1
        
        # Get history with user information
        history_with_users = await self.repository.get_history_with_users(case_id)
        
        history_entries = []
        for history, history_user in history_with_users:
            history_entries.append(FormEHistoryEntry(
                id=history.id,
                version=history.version,
                submitted_at=history.submitted_at,
                user_name=f"{history_user.first_name} {history_user.last_name}".strip()
            ))
        
        return FormEHistoryResponse(
            current_version=current_version,
            history=history_entries
        )

    async def get_version(self, case_id: UUID4, version: int, user: User) -> FormEVersionResponse:
        """Get specific version of Form E"""
        
        # Check permissions
        if not self.repository.has_permission(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to view Form E history"
            )
        
        history_entry = await self.repository.get_version(case_id, version)
        if not history_entry:
            raise HTTPException(status_code=404, detail="Version not found")
        
        # Convert history entry to response format
        return FormEVersionResponse(
            version=history_entry.version,
            general_information=GeneralInformationData(**(history_entry.general_information or {})),
            financial_details=FinancialDetailsData(**(history_entry.financial_details or {})),
            other_information=OtherInformationData(**(history_entry.other_information or {})),
            sought_outcome=SoughtOutcomeData(**(history_entry.sought_outcome or {})),
            submitted_at=history_entry.submitted_at
        )

    def _convert_to_response(self, form_e) -> FormEResponse:
        """Convert Form E model to response format"""
        return FormEResponse(
            id=form_e.id,
            case_id=form_e.case_id,
            general_information=GeneralInformationData(**(form_e.general_information or {})),
            financial_details=FinancialDetailsData(**(form_e.financial_details or {})),
            other_information=OtherInformationData(**(form_e.other_information or {})),
            sought_outcome=SoughtOutcomeData(**(form_e.sought_outcome or {})),
            submitted_at=form_e.submitted_at,
            created_at=form_e.created_at
        )

    async def _notify_submission(self, case_id: UUID4, user: User):
        """Send notification about Form E submission"""
        try:
            case = self.repository.get_case_by_id(case_id)
            if not case:
                return
            
            # Notify the other party about submission
            recipient_id = case.advisor_id if user.id == case.client_id else case.client_id
            if not recipient_id:
                return
            
            recipient = self.repository.get_user_by_id(recipient_id)
            if not recipient:
                return
            
            # Send submission notification (implement with your notification system)
            logger.info(f"Form E submission notification sent to {recipient.email} for case {case.case_number}")
            
        except Exception as e:
            logger.error(f"Failed to send Form E submission notification: {str(e)}")
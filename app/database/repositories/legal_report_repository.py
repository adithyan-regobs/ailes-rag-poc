from sqlmodel import Session, select
from typing import List, Optional, Dict, Any
from app.models.legal_report import LegalReport, LegalReportHistory
from app.models.user import User
from app.models.case import Case
from app.models.enums import UserRole
from pydantic import UUID4
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class LegalReportRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_current_by_case_id(self, case_id: UUID4) -> Optional[LegalReport]:
        """Get current active legal report for a case"""
        return self.session.exec(
            select(LegalReport).where(
                LegalReport.case_id == case_id,
                LegalReport.is_current == True,
                LegalReport.status == "active"
            )
        ).first()

    def get_all_by_case_id(self, case_id: UUID4) -> List[LegalReport]:
        """Get all legal reports for a case (for history)"""
        return self.session.exec(
            select(LegalReport)
            .where(LegalReport.case_id == case_id)
            .order_by(LegalReport.version.desc())
        ).all()

    def create_report(
        self,
        case_id: UUID4,
        created_by_user_id: UUID4,
        judgment_report: str,
        explanatory_report: Optional[str] = None,
        chat_summary_used: Optional[str] = None,
        form_e_data_used: Optional[Dict[str, Any]] = None,
        legal_laws_used: Optional[str] = None
    ) -> LegalReport:
        """Create a new legal report"""
        
        # Check if there's an existing current report and archive it
        existing_report = self.get_current_by_case_id(case_id)
        next_version = 1
        
        if existing_report:
            # Archive current report to history
            self._archive_to_history(existing_report, created_by_user_id, "new_version")
            # Mark current as not current
            existing_report.is_current = False
            self.session.add(existing_report)
            next_version = existing_report.version + 1
        
        # Create new report
        report = LegalReport(
            case_id=case_id,
            created_by_user_id=created_by_user_id,
            judgment_report=judgment_report,
            explanatory_report=explanatory_report,
            chat_summary_used=chat_summary_used,
            form_e_data_used=form_e_data_used,
            legal_laws_used=legal_laws_used,
            version=next_version,
            is_current=True,
            status="active",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        self.session.add(report)
        self.session.commit()
        self.session.refresh(report)
        return report

    def update_report(
        self,
        report_id: UUID4,
        updated_by_user_id: UUID4,
        judgment_report: Optional[str] = None,
        explanatory_report: Optional[str] = None,
        change_description: Optional[str] = None
    ) -> LegalReport:
        """Update an existing legal report"""
        
        report = self.session.get(LegalReport, report_id)
        if not report:
            raise ValueError("Legal report not found")
        
        # Track what fields are changing
        changed_fields = []
        if judgment_report and judgment_report != report.judgment_report:
            changed_fields.append("judgment_report")
        if explanatory_report and explanatory_report != report.explanatory_report:
            changed_fields.append("explanatory_report")
        
        if not changed_fields:
            return report  # No changes to make
        
        # Archive current version to history
        self._archive_to_history(report, updated_by_user_id, change_description, changed_fields)
        
        # Update the report
        if judgment_report:
            report.judgment_report = judgment_report
        if explanatory_report:
            report.explanatory_report = explanatory_report
        
        report.version += 1
        report.updated_at = datetime.utcnow()
        
        self.session.add(report)
        self.session.commit()
        self.session.refresh(report)
        return report

    def _archive_to_history(
        self,
        report: LegalReport,
        changed_by_user_id: UUID4,
        change_description: Optional[str] = None,
        changed_fields: Optional[List[str]] = None
    ) -> LegalReportHistory:
        """Archive current report version to history"""
        
        history = LegalReportHistory(
            report_id=report.id,
            version=report.version,
            judgment_report=report.judgment_report,
            explanatory_report=report.explanatory_report,
            changed_by_user_id=changed_by_user_id,
            change_description=change_description,
            changed_fields=changed_fields,
            created_at=datetime.utcnow()
        )
        
        self.session.add(history)
        self.session.commit()
        self.session.refresh(history)
        return history

    def get_history(self, case_id: UUID4) -> List[LegalReportHistory]:
        """Get history of all report changes for a case"""
        report = self.get_current_by_case_id(case_id)
        if not report:
            return []
        
        return self.session.exec(
            select(LegalReportHistory)
            .where(LegalReportHistory.report_id == report.id)
            .order_by(LegalReportHistory.version.desc())
        ).all()

    def get_history_with_users(self, case_id: UUID4) -> List[tuple[LegalReportHistory, User]]:
        """Get history with user information"""
        report = self.get_current_by_case_id(case_id)
        if not report:
            return []
        
        return self.session.exec(
            select(LegalReportHistory, User)
            .join(User, LegalReportHistory.changed_by_user_id == User.id)
            .where(LegalReportHistory.report_id == report.id)
            .order_by(LegalReportHistory.version.desc())
        ).all()

    def get_version(self, case_id: UUID4, version: int) -> Optional[LegalReportHistory]:
        """Get a specific version of a report"""
        report = self.get_current_by_case_id(case_id)
        if not report:
            return None
        
        return self.session.exec(
            select(LegalReportHistory)
            .where(
                LegalReportHistory.report_id == report.id,
                LegalReportHistory.version == version
            )
        ).first()

    def delete_report(self, case_id: UUID4) -> bool:
        """Delete a legal report and its history"""
        report = self.get_current_by_case_id(case_id)
        if not report:
            return False
        
        # Delete history entries first
        history_entries = self.session.exec(
            select(LegalReportHistory).where(LegalReportHistory.report_id == report.id)
        ).all()
        
        for entry in history_entries:
            self.session.delete(entry)
        
        # Delete the report
        self.session.delete(report)
        self.session.commit()
        return True

    def get_case_by_id(self, case_id: UUID4) -> Optional[Case]:
        """Get case by ID"""
        return self.session.get(Case, case_id)

    def get_user_by_id(self, user_id: UUID4) -> Optional[User]:
        """Get user by ID"""
        return self.session.get(User, user_id)

    def has_judgment_access(self, case_id: UUID4, user_id: UUID4) -> bool:
        """Check if user has permission to access judgment reports (client or advisor)"""
        case = self.get_case_by_id(case_id)
        if not case:
            return False
        
        # Client always has access
        if user_id == case.client_id:
            return True
        
        # Assigned advisor has access (if one is assigned)
        if case.advisor_id and user_id == case.advisor_id:
            return True
            
        return False

    def has_explanatory_access(self, case_id: UUID4, user_id: UUID4) -> bool:
        """Check if user has permission to access explanatory reports (advisor only)"""
        case = self.get_case_by_id(case_id)
        if not case:
            return False
        
        # Only assigned advisor can access explanatory reports
        return user_id == case.advisor_id

    def has_create_access(self, case_id: UUID4, user_id: UUID4) -> bool:
        """Check if user can create/update reports (client or advisor)"""
        case = self.get_case_by_id(case_id)
        if not case:
            return False
        
        # Client always has create access
        if user_id == case.client_id:
            return True
            
        # Assigned advisor has create access (if one is assigned)
        if case.advisor_id and user_id == case.advisor_id:
            return True
            
        return False
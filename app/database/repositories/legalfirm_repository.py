from sqlmodel import Session, select, func
from typing import List, Optional
from datetime import datetime
from app.models.legalfirm import Legalfirm

class LegalfirmRepository:
    def __init__(self, session: Session):
        self.session = session

    def count_all(self) -> int:
        return self.session.exec(select(func.count(Legalfirm.id))).one()

    def get_all_ordered(self) -> List[Legalfirm]:
        return self.session.exec(
            select(Legalfirm).order_by(Legalfirm.name)
        ).all()

    def get_active_firms(self, search: Optional[str] = None, limit: int = 50, offset: int = 0) -> List[Legalfirm]:
        """Get active legal firms with optional search"""
        query = select(Legalfirm).where(Legalfirm.status == "active")
        
        if search:
            query = query.where(Legalfirm.name.ilike(f"%{search}%"))
        
        query = query.order_by(Legalfirm.name).offset(offset).limit(limit)
        return self.session.exec(query).all()

    def get_by_name(self, name: str) -> Optional[Legalfirm]:
        """Get legal firm by name (case-insensitive)"""
        return self.session.exec(
            select(Legalfirm).where(func.lower(Legalfirm.name) == func.lower(name))
        ).first()

    def create_firm(self, name: str, domain: Optional[str] = None, contact_email: Optional[str] = None) -> Legalfirm:
        """Create new legal firm"""
        # Convert empty strings to None to avoid unique constraint violations
        domain = domain.strip() if domain else None
        domain = None if domain == "" else domain
        contact_email = contact_email.strip() if contact_email else None
        contact_email = None if contact_email == "" else contact_email
        
        new_firm = Legalfirm(
            name=name.strip(),
            domain=domain,
            contact_email=contact_email,
            status="active"
        )
        self.session.add(new_firm)
        self.session.commit()
        self.session.refresh(new_firm)
        return new_firm
from datetime import datetime
from typing import List, Optional, Dict

from pydantic import UUID4
from sqlalchemy.orm import selectinload
from sqlmodel import Session, or_, select, func

from app.models.case import Case
from app.models.enums import UserRole
from app.models.user import User


class ClientRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_clients_with_case_stats(
        self,
        has_active_cases: Optional[bool] = None,
        has_advisor: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict]:
        """Return clients along with aggregated case statistics."""
        # Base query for all clients
        clients_query = select(User).where(User.role == UserRole.CLIENT)

        # ── Filter: active cases ──────────────────────────────────────────────
        if has_active_cases is not None:
            active_case_subq = (
                select(Case.client_id)
                .where(or_(Case.status == "active", Case.status == "pending_advisor"))
            )
            if has_active_cases:
                clients_query = clients_query.where(User.id.in_(active_case_subq))
            else:
                clients_query = clients_query.where(User.id.not_in(active_case_subq))

        # ── Filter: advisor assignment ───────────────────────────────────────
        if has_advisor is not None:
            advisor_case_subq = (
                select(Case.client_id).where(Case.advisor_id.is_not(None)).distinct()
            )
            if has_advisor:
                clients_query = clients_query.where(User.id.in_(advisor_case_subq))
            else:
                clients_query = clients_query.where(User.id.not_in(advisor_case_subq))

        # ── Pagination & ordering ────────────────────────────────────────────
        clients_query = (
            clients_query.order_by(User.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        clients: List[User] = self.session.exec(clients_query).all()

        # ── Batched client stats (optimized from N+1) ───────────────────────
        if not clients:
            return []
            
        # Get all client IDs
        client_ids = [client.id for client in clients]
        
        # Batch query 1: Total cases per client
        total_cases_query = (
            select(Case.client_id, func.count(Case.id).label('total'))
            .where(Case.client_id.in_(client_ids))
            .group_by(Case.client_id)
        )
        total_cases_data = {client_id: total for client_id, total in self.session.exec(total_cases_query).all()}
        
        # Batch query 2: Status counts per client
        status_counts_query = (
            select(Case.client_id, Case.status, func.count(Case.id).label('count'))
            .where(Case.client_id.in_(client_ids))
            .group_by(Case.client_id, Case.status)
        )
        status_counts_data = {}
        for client_id, status, count in self.session.exec(status_counts_query).all():
            if client_id not in status_counts_data:
                status_counts_data[client_id] = {}
            status_counts_data[client_id][status] = count
        
        # Batch query 3: Cases with advisor per client
        advisor_counts_query = (
            select(Case.client_id, func.count(Case.id).label('with_advisor'))
            .where(Case.client_id.in_(client_ids))
            .where(Case.advisor_id.is_not(None))
            .group_by(Case.client_id)
        )
        advisor_counts_data = {client_id: count for client_id, count in self.session.exec(advisor_counts_query).all()}
        
        # Batch query 4: Average resolution time per client
        resolution_query = (
            select(
                Case.client_id,
                func.avg(func.extract("epoch", Case.updated_at - Case.created_at) / 86_400).label('avg_days')
            )
            .where(Case.client_id.in_(client_ids))
            .where(Case.status == "completed")
            .group_by(Case.client_id)
        )
        resolution_data = {client_id: avg_days for client_id, avg_days in self.session.exec(resolution_query).all()}
        
        # Build result with batched data
        result: List[Dict] = []
        for client in clients:
            client_id = client.id
            total_cases = total_cases_data.get(client_id, 0)
            status_dict = status_counts_data.get(client_id, {})
            cases_with_advisor = advisor_counts_data.get(client_id, 0)
            avg_resolution_time = resolution_data.get(client_id)
            
            stats = {
                "total_cases": total_cases,
                "cases_by_status": status_dict,
                "active_cases": status_dict.get("active", 0) + status_dict.get("pending_advisor", 0),
                "closed_cases": status_dict.get("completed", 0),
                "cases_with_advisor": cases_with_advisor,
                "cases_without_advisor": total_cases - cases_with_advisor,
                "avg_resolution_days": round(avg_resolution_time, 1) if avg_resolution_time else None,
            }
            result.append({"client": client, "stats": stats})

        return result

    def get_client_by_id_with_cases(self, client_id: UUID4, limit: int = 20, offset: int = 0) -> Optional[Dict]:
        """Return a single client plus paginated cases and stats."""
        client = (
            self.session.exec(
                select(User)
                .where(User.id == client_id)
                .where(User.role == UserRole.CLIENT)
            ).first()
        )
        if not client:
            return None

        # Get paginated cases
        cases = self.session.exec(
            select(Case)
            .options(selectinload(Case.advisor))
            .where(Case.client_id == client_id)
            .order_by(Case.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        
        # Get total case count for pagination info
        total_cases = self.session.exec(
            select(func.count(Case.id)).where(Case.client_id == client_id)
        ).one()

        return {
            "client": client,
            "cases": cases,
            "stats": self.get_client_case_stats(client_id),
            "pagination": {
                "total": total_cases,
                "limit": limit,
                "offset": offset,
                "has_next": offset + len(cases) < total_cases
            }
        }

    def get_client_case_stats(self, client_id: UUID4) -> Dict:
        """Aggregate statistics for a specific client."""
        # Total cases
        total_cases = self.session.exec(
            select(func.count(Case.id)).where(Case.client_id == client_id)
        ).one()

        # Cases per status
        status_counts = self.session.exec(
            select(Case.status, func.count(Case.id))
            .where(Case.client_id == client_id)
            .group_by(Case.status)
        ).all()
        status_dict = {status: count for status, count in status_counts}

        # Advisor assignment counts
        cases_with_advisor = self.session.exec(
            select(func.count(Case.id))         
            .where(Case.client_id == client_id)
            .where(Case.advisor_id.is_not(None))
        ).one()
        cases_without_advisor = total_cases - cases_with_advisor

        # Average resolution time (days) for closed cases
        avg_resolution_time = self.session.exec(
            select(
                func.avg(
                    func.extract("epoch", Case.updated_at - Case.created_at) / 86_400
                )
            )
            .where(Case.client_id == client_id)
            .where(Case.status == "completed")
        ).one()

        return {
            "total_cases": total_cases,
            "cases_by_status": status_dict,
            "active_cases": status_dict.get("active", 0)
            + status_dict.get("pending_advisor", 0), 
            "closed_cases": status_dict.get("completed", 0),
            "cases_with_advisor": cases_with_advisor,
            "cases_without_advisor": cases_without_advisor,
            "avg_resolution_days": round(avg_resolution_time, 1)
            if avg_resolution_time
            else None,
        }

    def get_clients_without_advisor(self, limit: int = 100) -> List[Dict]:
        """Return clients who have open/in-progress cases without advisors."""
        unassigned_subq = (
            select(Case.client_id, func.count(Case.id).label("unassigned_count"))
            .where(Case.advisor_id.is_(None))
            .where(or_(Case.status == "active", Case.status == "pending_advisor"))
            .group_by(Case.client_id)
            .subquery()
        )

        query = (
            select(User, unassigned_subq.c.unassigned_count)
            .join(unassigned_subq, User.id == unassigned_subq.c.client_id)
            .where(User.role == UserRole.CLIENT)
            .order_by(unassigned_subq.c.unassigned_count.desc())
            .limit(limit)
        )

        results = self.session.exec(query).all()
        return [
            {"client": client, "unassigned_cases_count": count}
            for client, count in results
        ]

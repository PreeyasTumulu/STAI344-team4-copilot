"""Agent tools for the Bicholia event planner workspace (COP-58).

Provides event-scoped tool calls for managing events, vendors, assignments, tasks,
and payments. Action tools (assign_vendor, add_task, update_assignment_status)
require user confirmation through the LangGraph interrupt gate.
"""
import json
from datetime import date
from typing import Any, Dict, List, Optional, Type
from pydantic import BaseModel, Field

from core.tools.registry import ToolRisk, ToolSpec
from core.workspace.models import AssignmentStatus, VendorCategory
from core.workspace.store import WorkspaceStore


# ---------------------------------------------------------------- schemas

class ListEventsInput(BaseModel):
    status: Optional[str] = Field(default=None, description="Optional status filter: planning, confirmed, in_progress, completed, cancelled.")


class GetEventInput(BaseModel):
    event_id: str = Field(description="ID of the event to retrieve (e.g. 'evt_mehta_wedding').")


class FindVendorsInput(BaseModel):
    category: Optional[str] = Field(default=None, description="Vendor category to filter by: venue, catering, photography, videography, florist, decor, music_dj, hair_makeup, invitations, transport, other.")
    event_id: Optional[str] = Field(default=None, description="Optional event ID context.")


class AssignVendorInput(BaseModel):
    event_id: str = Field(description="ID of the event to assign the vendor to.")
    vendor_id: str = Field(description="ID of the vendor to assign.")
    role: Optional[str] = Field(default=None, description="Specific role or service provided (e.g., 'Floral Mandap', 'Grand Ballroom').")
    quoted_amount: Optional[float] = Field(default=None, ge=0, description="Estimated or quoted amount in local currency (e.g. INR).")
    contracted_amount: Optional[float] = Field(default=None, ge=0, description="Final agreed contracted amount if signed.")
    notes: Optional[str] = Field(default=None, description="Notes on contract terms, inclusions, or deadlines.")


class AddTaskInput(BaseModel):
    event_id: str = Field(description="ID of the event to add the task to.")
    title: str = Field(description="Description/title of the action item or task.")
    due_date: Optional[str] = Field(default=None, description="Due date in YYYY-MM-DD format.")
    owner: Optional[str] = Field(default=None, description="Person responsible for executing this task.")
    notes: Optional[str] = Field(default=None, description="Additional context or checklist items.")


class ListPaymentsDueInput(BaseModel):
    days: int = Field(default=30, ge=1, le=365, description="Number of days ahead to look for due or overdue payments.")
    event_id: Optional[str] = Field(default=None, description="Optional event ID filter.")


class UpdateAssignmentStatusInput(BaseModel):
    assignment_id: str = Field(description="ID of the assignment to update.")
    status: str = Field(description="New status: inquiry, quoted, contracted, confirmed, completed, cancelled.")


class SearchDocumentsInput(BaseModel):
    query: str = Field(description="Search question or query to look up in contracts, vendor quotes, and floor plans.")
    event_id: Optional[str] = Field(default=None, description="Event ID to scope document search to. If omitted and an event is active, it is scoped automatically.")
    vendor_id: Optional[str] = Field(default=None, description="Optional vendor ID to further filter documents to a specific vendor.")


# ---------------------------------------------------------------- tool functions factory

def build_workspace_tools(
    store: Optional[WorkspaceStore] = None,
    vector_store: Optional[Any] = None,
    embedder: Optional[Any] = None,
) -> Dict[str, ToolSpec]:
    """Builds the workspace tools bound to a WorkspaceStore and VectorStore instance."""
    if store is None:
        store = WorkspaceStore()

    def list_events(status: Optional[str] = None) -> str:
        events = store.list_events(status=status)
        if not events:
            return "No events found."
        items = []
        for e in events:
            date_str = str(e.event_date) if e.event_date else "TBD"
            budget_str = f"Budget: {e.budget:,.0f}" if e.budget else "No budget set"
            items.append(f"- [{e.id}] {e.title} ({e.event_type.title()}) on {date_str} at {e.venue or 'TBD'} | Status: {e.status.value} | {budget_str}")
        return "\n".join(items)

    def get_event(event_id: str) -> str:
        evt = store.get_event(event_id)
        if not evt:
            return f"Error: Event '{event_id}' not found."
        assignments = store.list_assignments(event_id=event_id)
        tasks = store.list_tasks(event_id=event_id)
        payments = store.list_payments(event_id=event_id)

        lines = [
            f"Event: {evt.title} ({evt.id})",
            f"Type: {evt.event_type.title()} | Status: {evt.status.value}",
            f"Date: {evt.event_date or 'TBD'} | Venue: {evt.venue or 'TBD'}",
            f"Guests: {evt.guest_count or 'N/A'} | Budget: {evt.budget or 'N/A'}",
            f"Notes: {evt.notes or 'None'}",
            f"\nAssigned Vendors ({len(assignments)}):"
        ]
        if not assignments:
            lines.append("  (None assigned yet)")
        for a in assignments:
            v = store.get_vendor(a.vendor_id)
            vname = v.name if v else a.vendor_id
            amt = f"₹{a.contracted_amount:,.0f}" if a.contracted_amount else (f"Quoted ₹{a.quoted_amount:,.0f}" if a.quoted_amount else "Unpriced")
            # IDs shown so the model can call update_assignment_status / filter by vendor (COP-62).
            lines.append(f"  - [{a.id}] {vname} [{a.vendor_id}] ({a.role or 'Vendor'}) | {a.status.value} | {amt}")

        open_tasks = [t for t in tasks if not t.is_done]
        lines.append(f"\nOpen Tasks ({len(open_tasks)} of {len(tasks)}):")
        for t in open_tasks:
            lines.append(f"  - [ ] {t.title} (Due: {t.due_date or 'No date'}, Owner: {t.owner or 'Unassigned'})")

        unpaid = [p for p in payments if p.status.value != "paid"]
        lines.append(f"\nUnpaid Payments ({len(unpaid)}):")
        for p in unpaid:
            lines.append(f"  - ₹{p.amount:,.0f} (Due: {p.due_date or 'TBD'}, Status: {p.status.value})")

        return "\n".join(lines)

    def find_vendors(category: Optional[str] = None, event_id: Optional[str] = None) -> str:
        vendors = store.list_vendors(category=category.lower() if category else None)
        if not vendors:
            return f"No vendors found for category '{category}'." if category else "No vendors registered in directory."
        items = []
        for v in vendors:
            rating_str = f"Rating: {v.rating}★" if v.rating else "Unrated"
            phone_str = f" | Phone: {v.phone}" if v.phone else ""
            email_str = f" | Email: {v.email}" if v.email else ""
            items.append(f"- [{v.id}] {v.name} ({v.category.value.title()}) | {rating_str}{phone_str}{email_str} — {v.notes or 'No notes'}")
        return "\n".join(items)

    def assign_vendor(event_id: str, vendor_id: str, role: Optional[str] = None,
                      quoted_amount: Optional[float] = None, contracted_amount: Optional[float] = None,
                      notes: Optional[str] = None) -> str:
        evt = store.get_event(event_id)
        if not evt:
            return f"Error: Cannot assign vendor. Event '{event_id}' does not exist."
        ven = store.get_vendor(vendor_id)
        if not ven:
            return f"Error: Cannot assign vendor. Vendor '{vendor_id}' does not exist."

        from core.workspace.models import Assignment, AssignmentStatus
        st = AssignmentStatus.CONTRACTED if contracted_amount is not None else (AssignmentStatus.QUOTED if quoted_amount is not None else AssignmentStatus.INQUIRY)
        asg = store.create_assignment(Assignment(
            event_id=event_id,
            vendor_id=vendor_id,
            role=role,
            quoted_amount=quoted_amount,
            contracted_amount=contracted_amount,
            status=st,
            notes=notes,
        ))
        amt_info = f"for ₹{contracted_amount:,.0f}" if contracted_amount else (f"quoted at ₹{quoted_amount:,.0f}" if quoted_amount else "status: inquiry")
        return f"Successfully assigned {ven.name} to {evt.title} ({amt_info}). Assignment ID: {asg.id}."

    def add_task(event_id: str, title: str, due_date: Optional[str] = None,
                 owner: Optional[str] = None, notes: Optional[str] = None) -> str:
        evt = store.get_event(event_id)
        if not evt:
            return f"Error: Cannot add task. Event '{event_id}' does not exist."

        parsed_date = None
        if due_date:
            try:
                parsed_date = date.fromisoformat(due_date.strip())
            except ValueError:
                return f"Error: Invalid due_date format '{due_date}'. Expected YYYY-MM-DD."

        from core.workspace.models import Task
        t = store.create_task(Task(
            event_id=event_id,
            title=title.strip(),
            due_date=parsed_date,
            owner=owner,
            notes=notes,
        ))
        due_str = f" due on {parsed_date}" if parsed_date else ""
        owner_str = f" (assigned to {owner})" if owner else ""
        return f"Task added to {evt.title}: '{t.title}'{due_str}{owner_str}. Task ID: {t.id}."

    def list_payments_due(days: int = 30, event_id: Optional[str] = None) -> str:
        payments = store.list_payments_due(days=days)
        if event_id:
            payments = [p for p in payments if p.event_id == event_id]
        if not payments:
            return f"No payments due within the next {days} days."
        items = []
        total_due = sum(p.amount for p in payments)
        for p in payments:
            asg = store.get_assignment(p.assignment_id) if p.assignment_id else None
            vname = "Vendor"
            if asg:
                v = store.get_vendor(asg.vendor_id)
                if v:
                    vname = v.name
            due_str = str(p.due_date) if p.due_date else "Immediate"
            items.append(f"- ₹{p.amount:,.0f} to {vname} (Due: {due_str}) | Status: {p.status.value} | Ref: {p.id}")
        items.append(f"\nTotal Due: ₹{total_due:,.0f} across {len(payments)} payments.")
        return "\n".join(items)

    def update_assignment_status(assignment_id: str, status: str) -> str:
        asg = store.get_assignment(assignment_id)
        if not asg:
            return f"Error: Assignment '{assignment_id}' does not exist."
        clean_status = status.strip().lower()
        try:
            valid_status = AssignmentStatus(clean_status)
        except ValueError:
            valid_options = ", ".join(s.value for s in AssignmentStatus)
            return f"Error: Invalid assignment status '{status}'. Valid options: {valid_options}."

        updated = store.update_assignment_status(assignment_id, valid_status)
        return f"Assignment '{assignment_id}' updated to {updated.status.value}."

    def search_documents(
        query: str,
        event_id: Optional[str] = None,
        vendor_id: Optional[str] = None,
    ) -> str:
        nonlocal vector_store, embedder
        if vector_store is None:
            from core.rag.store import VectorStore
            vector_store = VectorStore()
        if embedder is None:
            from core.rag.embedder import EmbeddingClient
            embedder = EmbeddingClient()
        try:
            query_emb = embedder.embed_text(query)
            chunks = vector_store.search(query_emb, top_k=3, event_id=event_id, vendor_id=vendor_id)
        except Exception as e:
            return f"Error retrieving documents: {e}"

        if not chunks:
            scope = f" for event '{event_id}'" if event_id else ""
            if vendor_id:
                scope += f" (vendor '{vendor_id}')"
            return f"No documents found{scope} matching query: {query}"

        items = []
        for c in chunks:
            hdr = f"[Source: {c['filename']} | Page: {c['page']}]"
            items.append(f"{hdr}\n{c['text']}")
        return "\n\n---\n\n".join(items)

    return {
        "list_events": ToolSpec(
            schema=ListEventsInput,
            risk=ToolRisk.READ_ONLY,
            description="List scheduled events in the workspace with date, venue, status, and budget.",
            func=list_events
        ),
        "get_event": ToolSpec(
            schema=GetEventInput,
            risk=ToolRisk.READ_ONLY,
            description="Get complete event details including assigned vendors, open tasks, and unpaid payments.",
            func=get_event
        ),
        "find_vendors": ToolSpec(
            schema=FindVendorsInput,
            risk=ToolRisk.READ_ONLY,
            description="Search the vendor directory by service category (e.g. florist, catering, venue, music_dj).",
            func=find_vendors
        ),
        "assign_vendor": ToolSpec(
            schema=AssignVendorInput,
            risk=ToolRisk.ACTION,
            description="[ACTION] Assign a vendor to an event with role and quoted/contracted price. Requires user confirmation.",
            func=assign_vendor
        ),
        "add_task": ToolSpec(
            schema=AddTaskInput,
            risk=ToolRisk.ACTION,
            description="[ACTION] Add a checklist item or task to an event. Requires user confirmation.",
            func=add_task
        ),
        "list_payments_due": ToolSpec(
            schema=ListPaymentsDueInput,
            risk=ToolRisk.READ_ONLY,
            description="List all upcoming or overdue payments due within N days across events.",
            func=list_payments_due
        ),
        "update_assignment_status": ToolSpec(
            schema=UpdateAssignmentStatusInput,
            risk=ToolRisk.ACTION,
            description="[ACTION] Change vendor assignment contract status (quoted, contracted, confirmed, completed, cancelled). Requires user confirmation.",
            func=update_assignment_status
        ),
        "search_documents": ToolSpec(
            schema=SearchDocumentsInput,
            risk=ToolRisk.READ_ONLY,
            description="Search per-event contracts, vendor quotes, and floor plans. Scoped to the event's documents.",
            func=search_documents
        ),
    }

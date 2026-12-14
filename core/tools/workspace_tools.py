"""Agent tools for the Bicholia event planner workspace (COP-58).

Provides event-scoped tool calls for managing events, vendors, assignments, tasks,
and payments. Action tools (assign_vendor, add_task, update_assignment_status)
require user confirmation through the LangGraph interrupt gate.
"""
import json
from datetime import date
from dataclasses import replace
from typing import Any, Dict, List, Optional, Type
from pydantic import BaseModel, Field

from core.privacy import untrusted
from core.tools.registry import ToolRisk, ToolSpec
from core.workspace.models import AssignmentStatus, TimelineItem, VendorCategory
from core.workspace.resolve import resolve_assignment, resolve_event, resolve_vendor
from core.workspace.store import WorkspaceStore


# ---------------------------------------------------------------- schemas

class ListEventsInput(BaseModel):
    status: Optional[str] = Field(default=None, description="Optional status filter: planning, confirmed, in_progress, completed, cancelled.")


class GetEventInput(BaseModel):
    event_id: str = Field(description="Event ID or title (e.g. 'evt_mehta_wedding' or 'Mehta Royal Wedding').")


class FindVendorsInput(BaseModel):
    category: Optional[str] = Field(default=None, description="Vendor category to filter by: venue, catering, photography, videography, florist, decor, music_dj, hair_makeup, invitations, transport, other.")
    event_id: Optional[str] = Field(default=None, description="Optional event ID or title context.")


class AssignVendorInput(BaseModel):
    event_id: str = Field(description="Event ID or title to assign the vendor to.")
    vendor_id: str = Field(description="Vendor ID or vendor name (e.g. 'ven_dj_aqeel' or 'DJ Aqeel').")
    role: Optional[str] = Field(default=None, description="Specific role or service provided (e.g., 'Floral Mandap', 'Grand Ballroom').")
    quoted_amount: Optional[float] = Field(default=None, ge=0, description="Estimated or quoted amount in local currency (e.g. INR).")
    contracted_amount: Optional[float] = Field(default=None, ge=0, description="Final agreed contracted amount if signed.")
    notes: Optional[str] = Field(default=None, description="Notes on contract terms, inclusions, or deadlines.")


class AddTaskInput(BaseModel):
    event_id: str = Field(description="Event ID or title to add the task to.")
    title: str = Field(description="Description/title of the action item or task.")
    due_date: Optional[str] = Field(default=None, description="Due date in YYYY-MM-DD format.")
    owner: Optional[str] = Field(default=None, description="Person responsible for executing this task.")
    notes: Optional[str] = Field(default=None, description="Additional context or checklist items.")


class ListPaymentsDueInput(BaseModel):
    days: int = Field(default=30, ge=1, le=365, description="Number of days ahead to look for due or overdue payments.")
    event_id: Optional[str] = Field(default=None, description="Optional event ID or title filter.")


class UpdateAssignmentStatusInput(BaseModel):
    assignment_id: str = Field(description="Assignment ID or vendor name/role (e.g. 'asg_mehta_caterer' or 'Royal Feast Catering').")
    status: str = Field(description="New status: inquiry, quoted, contracted, confirmed, completed, cancelled.")


class SearchDocumentsInput(BaseModel):
    query: str = Field(description="Search question or query to look up in contracts, vendor quotes, and floor plans.")
    event_id: Optional[str] = Field(default=None, description="Event ID or title to scope document search to. If omitted and an event is active, it is scoped automatically.")
    vendor_id: Optional[str] = Field(default=None, description="Optional vendor ID or vendor name to further filter documents to a specific vendor.")


class ListTimelineInput(BaseModel):
    event_id: str = Field(description="Event ID or title whose run-of-show timeline to list.")
    vendor_id: Optional[str] = Field(default=None, description="Optional vendor ID or vendor name to filter timeline items for one vendor.")


class AddTimelineItemInput(BaseModel):
    event_id: str = Field(description="Event ID or title to add the run-of-show item to.")
    time: str = Field(description="Scheduled start time in 24-hour HH:MM format (e.g. '14:00', '18:30').")
    title: str = Field(description="Title of the schedule item (e.g. 'Baraat arrival', 'Cake cutting').")
    vendor_id: Optional[str] = Field(default=None, description="Optional vendor ID or vendor name responsible for this item.")
    call_time: Optional[str] = Field(default=None, description="Optional vendor arrival/setup call time in HH:MM format (e.g. '12:00').")
    notes: Optional[str] = Field(default=None, description="Optional setup instructions or cue notes.")


class MoveTimelineItemInput(BaseModel):
    item_id: str = Field(description="ID of the timeline item to reschedule (e.g. 'tl_mehta_florist').")
    time: str = Field(description="New scheduled time in 24-hour HH:MM format.")
    call_time: Optional[str] = Field(default=None, description="Optional updated vendor call time in HH:MM format.")


class EventWeatherInput(BaseModel):
    event_id: Optional[str] = Field(default=None, description="Only this outdoor event. Omit for all of them.")


class MarkPaymentPaidInput(BaseModel):
    payment_id: str = Field(description="ID of the payment to mark as paid (e.g. 'pay_mehta_rosa_adv').")
    paid_on: Optional[str] = Field(default=None, description="Payment date in YYYY-MM-DD format. Defaults to today if omitted.")
    amount: Optional[float] = Field(default=None, gt=0, description="Optional final paid amount override if different from scheduled amount.")


class ListPeopleInput(BaseModel):
    event_id: Optional[str] = Field(default=None, description="Optional event ID to filter registered people.")
    role: Optional[str] = Field(default=None, description="Optional role filter: client, guest, vendor_contact.")
    include_withdrawn: bool = Field(default=False, description="Include people who withdrew consent (contact details remain redacted).")


class GetPersonInput(BaseModel):
    person_id: str = Field(description="ID of the person record to retrieve (e.g. 'per_mehta_priya').")


# ---------------------------------------------------------------- tool functions factory

def build_workspace_tools(
    store: Optional[WorkspaceStore] = None,
    vector_store: Optional[Any] = None,
    embedder: Optional[Any] = None,
) -> Dict[str, ToolSpec]:
    """Builds the workspace tools bound to a WorkspaceStore and VectorStore instance."""
    if store is None:
        store = WorkspaceStore()

    def get_event_weather(event_id: Optional[str] = None) -> str:
        from core.integrations import weather
        saved = weather.forecasts(store, event_id=event_id)
        if not saved:
            return "No saved forecast. The planner can update it on the Today page (outdoor events within 15 days)."
        return "\n".join(f"{weather.describe(i)} (fetched {i['fetched_at']})" for i in saved)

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
        evt, err = resolve_event(store, event_id)
        if err:
            return err
        resolved_event_id = evt.id
        assignments = store.list_assignments(event_id=resolved_event_id)
        tasks = store.list_tasks(event_id=resolved_event_id)
        payments = store.list_payments(event_id=resolved_event_id)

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
            lines.append(f"  - [{p.id}] ₹{p.amount:,.0f} (Due: {p.due_date or 'TBD'}, Status: {p.status.value})")

        timeline = store.list_timeline_items(event_id=resolved_event_id)
        lines.append(f"\nRun of Show / Timeline ({len(timeline)}):")
        for it in timeline:
            ct = f", Call time: {it.call_time}" if it.call_time else ""
            lines.append(f"  - [{it.id}] {it.time} — {it.title}{ct}")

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
        evt, err = resolve_event(store, event_id, strict=True)
        if err:
            return err
        ven, verr = resolve_vendor(store, vendor_id, strict=True)
        if verr:
            return verr

        from core.workspace.models import Assignment, AssignmentStatus
        st = AssignmentStatus.CONTRACTED if contracted_amount is not None else (AssignmentStatus.QUOTED if quoted_amount is not None else AssignmentStatus.INQUIRY)
        asg = store.create_assignment(Assignment(
            event_id=evt.id,
            vendor_id=ven.id,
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
        evt, err = resolve_event(store, event_id, strict=True)
        if err:
            return err

        parsed_date = None
        if due_date:
            try:
                parsed_date = date.fromisoformat(due_date.strip())
            except ValueError:
                return f"Error: Invalid due_date format '{due_date}'. Expected YYYY-MM-DD."

        from core.workspace.models import Task
        t = store.create_task(Task(
            event_id=evt.id,
            title=title.strip(),
            due_date=parsed_date,
            owner=owner,
            notes=notes,
        ))
        due_str = f" due on {parsed_date}" if parsed_date else ""
        owner_str = f" (assigned to {owner})" if owner else ""
        return f"Task added to {evt.title}: '{t.title}'{due_str}{owner_str}. Task ID: {t.id}."

    def list_payments_due(days: int = 30, event_id: Optional[str] = None) -> str:
        resolved_event_id = event_id
        if event_id:
            evt, err = resolve_event(store, event_id)
            if err:
                return err
            resolved_event_id = evt.id
        payments = store.list_payments_due(days=days)
        if resolved_event_id:
            payments = [p for p in payments if p.event_id == resolved_event_id]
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
        asg, err = resolve_assignment(store, assignment_id, strict=True)
        if err:
            return err
        clean_status = status.strip().lower()
        try:
            valid_status = AssignmentStatus(clean_status)
        except ValueError:
            valid_options = ", ".join(s.value for s in AssignmentStatus)
            return f"Error: Invalid assignment status '{status}'. Valid options: {valid_options}."

        updated = store.update_assignment_status(asg.id, valid_status)
        return f"Assignment '{asg.id}' updated to {updated.status.value}."

    def search_documents(
        query: str,
        event_id: Optional[str] = None,
        vendor_id: Optional[str] = None,
    ) -> str:
        nonlocal vector_store, embedder
        if event_id and not store.get_event(event_id) and store.list_events():
            evt, err = resolve_event(store, event_id)
            if evt:
                event_id = evt.id
            elif err and ("Multiple" in err or "Ambiguous" in err):
                return err
        if vendor_id and not store.get_vendor(vendor_id) and store.list_vendors():
            ven, verr = resolve_vendor(store, vendor_id)
            if ven:
                vendor_id = ven.id
            elif verr and ("Multiple" in verr or "Ambiguous" in verr):
                return verr

        if vector_store is None:
            from core.rag.store import VectorStore
            vector_store = VectorStore()
        if embedder is None:
            from core.rag.embedder import EmbeddingClient
            embedder = EmbeddingClient()
        try:
            query_emb = embedder.embed_text(query)
            try:
                chunks = vector_store.search(
                    query_emb, top_k=3, event_id=event_id, vendor_id=vendor_id, query_text=query
                )
            except TypeError:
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
            note = untrusted.warning(c["text"], f"{c['filename']} (page {c['page']})")
            items.append(f"{hdr}\n" + (f"{note}\n" if note else "") + c["text"])  # COP-63
        return "\n\n---\n\n".join(items)

    def list_timeline(event_id: str, vendor_id: Optional[str] = None) -> str:
        evt, err = resolve_event(store, event_id)
        if err:
            return err
        resolved_vendor_id = vendor_id
        if vendor_id:
            ven, verr = resolve_vendor(store, vendor_id)
            if verr:
                return verr
            resolved_vendor_id = ven.id
        items = store.list_timeline_items(event_id=evt.id, vendor_id=resolved_vendor_id)
        if not items:
            scope = f" for vendor '{resolved_vendor_id}'" if resolved_vendor_id else ""
            return f"No timeline items found for {evt.title}{scope}."
        lines = [f"Run of Show — {evt.title} ({len(items)} item(s)):"]
        for it in items:
            vname = ""
            if it.vendor_id:
                v = store.get_vendor(it.vendor_id)
                vname = f" | Vendor: {v.name if v else it.vendor_id}"
            ct = f" | Call time: {it.call_time}" if it.call_time else ""
            note = f" | {it.notes}" if it.notes else ""
            lines.append(f"- [{it.id}] {it.time} | {it.title}{vname}{ct}{note}")
        return "\n".join(lines)

    def add_timeline_item(
        event_id: str,
        time: str,
        title: str,
        vendor_id: Optional[str] = None,
        call_time: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> str:
        evt, err = resolve_event(store, event_id, strict=True)
        if err:
            return err
        resolved_vendor_id = None
        if vendor_id:
            ven, verr = resolve_vendor(store, vendor_id, strict=True)
            if verr:
                return verr
            resolved_vendor_id = ven.id
        item = store.create_timeline_item(TimelineItem(
            event_id=evt.id,
            time=time.strip(),
            title=title.strip(),
            vendor_id=resolved_vendor_id,
            call_time=call_time.strip() if call_time else None,
            notes=notes.strip() if notes else None,
        ))
        ct_str = f" (call time {item.call_time})" if item.call_time else ""
        return f"Added timeline item [{item.id}] to {evt.title}: {item.time} — {item.title}{ct_str}."

    def move_timeline_item(
        item_id: str,
        time: str,
        call_time: Optional[str] = None,
    ) -> str:
        existing = store.get_timeline_item(item_id)
        if not existing:
            return f"Error: Timeline item '{item_id}' not found."
        updates: Dict[str, Any] = {"time": time.strip()}
        if call_time is not None:
            updates["call_time"] = call_time.strip()
        updated = store.update_timeline_item(item_id, updates)
        ct_str = f" (call time {updated.call_time})" if updated and updated.call_time else ""
        return f"Moved timeline item '{existing.title}' [{item_id}] from {existing.time} to {updated.time}{ct_str}."

    def mark_payment_paid(
        payment_id: str,
        paid_on: Optional[str] = None,
        amount: Optional[float] = None,
    ) -> str:
        parsed_date = None
        if paid_on:
            try:
                parsed_date = date.fromisoformat(paid_on.strip())
            except ValueError:
                return f"Error: Invalid paid_on format '{paid_on}'. Expected YYYY-MM-DD."
        try:
            updated = store.mark_payment_paid(payment_id=payment_id, paid_on=parsed_date, amount=amount)
        except ValueError as e:
            return f"Error: {e}"
        if not updated:
            return f"Error: Payment '{payment_id}' does not exist."
        return f"Payment [{updated.id}] of ₹{updated.amount:,.0f} marked as paid on {updated.paid_date}."

    def list_people(
        event_id: Optional[str] = None,
        role: Optional[str] = None,
        include_withdrawn: bool = False,
    ) -> str:
        people = store.list_people(
            event_id=event_id,
            role=role,
            include_withdrawn=include_withdrawn,
        )
        if not people:
            return "No registered people found matching the filter."
        lines = []
        for p in people:
            minor_tag = " [MINOR]" if p.is_minor else ""
            if p.is_withdrawn:
                lines.append(
                    f"- [{p.id}] {p.name} ({p.role.value}){minor_tag} | Consent WITHDRAWN ({p.withdrawn_at}) | contact [REDACTED]"
                )
            else:
                contact_parts = [c for c in (p.email, p.phone) if c]
                contact_str = " / ".join(contact_parts) if contact_parts else (f"guardian: {p.guardian_name}" if p.guardian_name else "no contact")
                notice_tag = f"notice:{p.notice_version or 'none'}"
                lines.append(
                    f"- [{p.id}] {p.name} ({p.role.value}){minor_tag} | {contact_str} | {notice_tag} | purpose: {p.purpose or 'unspecified'}"
                )
        return "\n".join(lines)

    def get_person(person_id: str) -> str:
        p = store.get_person(person_id)
        if not p:
            return f"Error: Person '{person_id}' not found."
        lines = [
            f"Person: {p.name} [{p.id}]",
            f"Role: {p.role.value} | Event: {p.event_id or 'none'} | Vendor: {p.vendor_id or 'none'}",
            f"Purpose: {p.purpose or 'unspecified'}",
            f"Notice: {p.notice_version or 'none'} (given: {p.notice_given_at or 'none'})",
            f"Consent: source={p.consent_source.value if p.consent_source else 'none'} | given={p.consent_given_at or 'none'} | withdrawn={p.withdrawn_at or 'no'}",
        ]
        if p.is_withdrawn:
            lines.append("Contact: [REDACTED - consent withdrawn]")
            if p.is_minor:
                lines.append(f"Minor: yes | Guardian: {p.guardian_name or 'unspecified'} ([REDACTED - consent withdrawn])")
        else:
            lines.append(f"Email: {p.email or 'none'} | Phone: {p.phone or 'none'}")
            if p.is_minor:
                lines.append(
                    f"Minor: yes | Guardian: {p.guardian_name or 'unspecified'} [{p.guardian_id or 'unlinked'}] ({p.guardian_contact or 'no contact'})"
                )
        if p.notes and not p.is_withdrawn:
            lines.append(f"Notes: {p.notes}")
        return "\n".join(lines)

    tools = {
        "get_event_weather": ToolSpec(
            schema=EventWeatherInput,
            risk=ToolRisk.READ_ONLY,
            description="Saved weather forecast for outdoor events (rain, temperature, wind).",
            func=get_event_weather
        ),
        "list_events": ToolSpec(
            schema=ListEventsInput,
            risk=ToolRisk.READ_ONLY,
            description="List scheduled events in the workspace with date, venue, status, and budget.",
            func=list_events
        ),
        "get_event": ToolSpec(
            schema=GetEventInput,
            risk=ToolRisk.READ_ONLY,
            description=(
                "Get workspace database summary for an event (date, venue, status, assigned vendor rows, tasks, DB payment rows). "
                "Does NOT contain text inside uploaded PDFs, contracts, quotes, remittance/bank details, or vendor setup plans — use search_documents for those."
            ),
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
        "mark_payment_paid": ToolSpec(
            schema=MarkPaymentPaidInput,
            risk=ToolRisk.ACTION,
            description="[ACTION] Mark a vendor payment as paid with payment date and optional amount override. Requires user confirmation.",
            func=mark_payment_paid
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
            description=(
                "ALWAYS use this tool for questions about uploaded contracts, vendor quotes, payment schedules or remittance/bank details in documents, "
                "cancellation/refund clauses, venue/setup access times, package inclusions, or floor plans. Scoped to the event's documents."
            ),
            func=search_documents
        ),
        "list_timeline": ToolSpec(
            schema=ListTimelineInput,
            risk=ToolRisk.READ_ONLY,
            description="List the run-of-show timeline for an event sorted by time, including vendor call times.",
            func=list_timeline
        ),
        "add_timeline_item": ToolSpec(
            schema=AddTimelineItemInput,
            risk=ToolRisk.ACTION,
            description="[ACTION] Add an item with time and optional vendor call time to an event's run of show. Requires user confirmation.",
            func=add_timeline_item
        ),
        "move_timeline_item": ToolSpec(
            schema=MoveTimelineItemInput,
            risk=ToolRisk.ACTION,
            description="[ACTION] Move/reschedule an existing run-of-show timeline item to a new time or vendor call time. Requires user confirmation.",
            func=move_timeline_item
        ),
        "list_people": ToolSpec(
            schema=ListPeopleInput,
            risk=ToolRisk.READ_ONLY,
            description="List clients, guests, or vendor contacts in the consent register, automatically redacting contact details if consent is withdrawn.",
            func=list_people
        ),
        "get_person": ToolSpec(
            schema=GetPersonInput,
            risk=ToolRisk.READ_ONLY,
            description="Get consent & notice details for a registered person, hiding contact fields if consent has been withdrawn.",
            func=get_person
        ),
    }

    def resolve_names(args: dict) -> tuple:
        """Canonical IDs for the names in an ACTION tool's arguments (COP-116)."""
        args, matched = dict(args), {}
        for key, resolver in (("event_id", resolve_event), ("vendor_id", resolve_vendor),
                              ("assignment_id", resolve_assignment)):
            if not args.get(key):
                continue
            item, err = resolver(store, args[key], strict=True)
            if err:
                return args, matched, err
            args[key] = item.id
            if key == "assignment_id":
                vendor, event = store.get_vendor(item.vendor_id), store.get_event(item.event_id)
                name = f"{vendor.name if vendor else item.vendor_id} on {event.title if event else item.event_id}"
            else:
                name = getattr(item, "title", None) or item.name
            matched[key] = f"{name} [{item.id}]"
        return args, matched, None

    return {name: replace(spec, resolve=resolve_names) if spec.risk == ToolRisk.ACTION else spec
            for name, spec in tools.items()}

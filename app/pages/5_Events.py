"""Events Board & Event Detail Page (COP-69 / U-12).

Provides:
- Kanban board / list view of events across stages (Inquiry, Booked, Planning, Final week, Done).
- Event Detail view with vendor team, tasks checklist, budget tracking (used vs planned),
  and document links.
- Vendor assignment modal directly from the event screen.
- Mobile-responsive layout for phone and desktop.
"""
import os
import sys
from datetime import date, datetime

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import get_workspace_store, render_sidebar_status
from core.privacy import minors
from core.workspace.models import (
    Assignment,
    AssignmentStatus,
    Event,
    EventStatus,
    PaymentStatus,
    Task,
    TimelineItem,
)

render_sidebar_status()

store = get_workspace_store()

# Initialize session state for active event selection
if "selected_event_id" not in st.session_state:
    st.session_state["selected_event_id"] = None

st.title("🎉 Events Board")
st.caption("Track celebrations from inquiry to final day, assign vendors, and monitor budgets.")

# Stage definitions for Kanban columns
STAGES = [
    ("Inquiry", ["inquiry"]),
    ("Booked", ["booked", "confirmed"]),
    ("Planning", ["planning"]),
    ("Final Week", ["final_week", "in_progress"]),
    ("Done", ["done", "completed"]),
]

# ---------------------------------------------------------------- Quick Create Event Expander
with st.expander("➕ Create New Event", expanded=False):
    with st.form("new_event_form", clear_on_submit=True):
        col_t1, col_t2 = st.columns([2, 1])
        title = col_t1.text_input("Event Title*", placeholder="e.g. Verma Sangeet & Reception")
        event_type = col_t2.selectbox("Event Type", ["wedding", "corporate", "birthday", "anniversary", "gala", "other"])

        col_d1, col_d2, col_d3 = st.columns(3)
        event_date = col_d1.date_input("Event Date", min_value=date.today())
        venue = col_d2.text_input("Venue", placeholder="e.g. Taj West End, Bengaluru")
        guest_count = col_d3.number_input("Estimated Guests", min_value=1, value=250, step=10)

        col_b1, col_b2 = st.columns(2)
        budget = col_b1.number_input("Total Budget (₹)", min_value=0.0, value=1500000.0, step=50000.0)
        status_choice = col_b2.selectbox("Initial Status", [s.value for s in EventStatus], index=0)

        outdoor = st.checkbox("Outdoor event (weather forecast on Today; write the venue as 'Venue, City')")
        notes = st.text_area("Event Notes / Vision", placeholder="Client preferences, theme, schedule details...")

        submitted = st.form_submit_button("Save Event", type="primary")
        if submitted:
            if not title.strip():
                st.error("Event title is required.")
            else:
                new_evt = Event(
                    title=title.strip(),
                    event_type=event_type,
                    event_date=event_date,
                    venue=venue.strip() if venue else None,
                    outdoor=outdoor,
                    guest_count=int(guest_count),
                    budget=float(budget),
                    status=EventStatus(status_choice),
                    notes=notes.strip() if notes else None,
                )
                created = store.create_event(new_evt)
                st.success(f"Created event '{created.title}'!")
                st.session_state["selected_event_id"] = created.id
                st.rerun()

all_events = store.list_events()

# ---------------------------------------------------------------- Event Selector / Navigation
col_nav1, col_nav2 = st.columns([3, 1])
view_mode = col_nav1.radio(
    "View Mode",
    ["📋 Kanban Board", "📑 Event Details", "📊 Summary Table"],
    horizontal=True,
    label_visibility="collapsed",
)

# ---------------------------------------------------------------- 1. KANBAN BOARD VIEW
if view_mode == "📋 Kanban Board":
    st.write("")
    if not all_events:
        st.info("No events yet. Create your first one under ➕ Create New Event above.")
    stage_cols = st.columns(len(STAGES))

    for idx, (stage_name, matching_statuses) in enumerate(STAGES):
        with stage_cols[idx]:
            # Filter events matching this stage
            stage_events = [
                e for e in all_events
                if (e.status.value if isinstance(e.status, EventStatus) else str(e.status)) in matching_statuses
            ]
            st.markdown(f"### {stage_name} ({len(stage_events)})")

            if not stage_events:
                st.caption("No events in this stage.")
            else:
                for evt in stage_events:
                    with st.container(border=True):
                        st.markdown(f"**{evt.title}**")
                        st.caption(f"📍 {evt.venue or 'Venue TBD'} · {evt.event_type.title()}")
                        if evt.event_date:
                            days_left = (evt.event_date - date.today()).days
                            if days_left > 0:
                                st.caption(f"🗓️ {evt.event_date.strftime('%d %b %Y')} ({days_left}d left)")
                            elif days_left == 0:
                                st.caption("🗓️ **Today!**")
                            else:
                                st.caption(f"🗓️ {evt.event_date.strftime('%d %b %Y')} (Past)")

                        # Budget & Vendors
                        assignments = store.list_assignments(event_id=evt.id)
                        total_committed = sum(
                            a.contracted_amount or a.quoted_amount or 0.0 for a in assignments
                        )
                        budget_str = f"₹{evt.budget:,.0f}" if evt.budget else "No budget"
                        st.caption(f"💰 Committed: ₹{total_committed:,.0f} / {budget_str}")
                        st.caption(f"👥 {len(assignments)} vendor(s) assigned")

                        if st.button("Details ➔", key=f"btn_det_{evt.id}", use_container_width=True):
                            st.session_state["selected_event_id"] = evt.id
                            st.rerun()

# ---------------------------------------------------------------- 2. EVENT DETAILS VIEW
elif view_mode == "📑 Event Details":
    if not all_events:
        st.info("No events found in workspace. Create one above to get started!")
    else:
        # Event Selector
        event_options = {f"{e.title} ({e.event_date or 'TBD'})": e.id for e in all_events}
        default_index = 0
        if st.session_state.get("selected_event_id"):
            ids = list(event_options.values())
            if st.session_state["selected_event_id"] in ids:
                default_index = ids.index(st.session_state["selected_event_id"])

        selected_label = st.selectbox("Select Event to Inspect", options=list(event_options.keys()), index=default_index)
        active_id = event_options[selected_label]
        st.session_state["selected_event_id"] = active_id
        current_event = store.get_event(active_id)

        if current_event:
            # Header Details Card
            with st.container(border=True):
                col_h1, col_h2 = st.columns([3, 1])
                col_h1.subheader(f"{current_event.title}")
                col_h1.markdown(f"**Type:** {current_event.event_type.title()} | **Date:** {current_event.event_date or 'TBD'} | **Venue:** {current_event.venue or 'TBD'} | **Guests:** {current_event.guest_count or 'TBD'}")
                if current_event.notes:
                    col_h1.caption(f"📝 {current_event.notes}")

                # Quick Status Changer
                current_st = current_event.status.value if isinstance(current_event.status, EventStatus) else str(current_event.status)
                all_status_values = [s.value for s in EventStatus]
                new_st = col_h2.selectbox(
                    "Stage / Status",
                    all_status_values,
                    index=all_status_values.index(current_st) if current_st in all_status_values else 0,
                    key=f"status_select_{current_event.id}",
                )
                if new_st != current_st:
                    store.update_event(current_event.id, {"status": EventStatus(new_st)})
                    st.toast(f"Status updated to {new_st}!")
                    st.rerun()

                is_outdoor = col_h2.checkbox("Outdoor", value=current_event.outdoor, key=f"outdoor_{current_event.id}")
                if is_outdoor != current_event.outdoor:
                    store.update_event(current_event.id, {"outdoor": is_outdoor})
                    st.rerun()

            # Financial Overview
            assignments = store.list_assignments(event_id=current_event.id)
            tasks = store.list_tasks(event_id=current_event.id)
            payments = store.list_payments(event_id=current_event.id)
            timeline_items = store.list_timeline_items(event_id=current_event.id)
            people = store.list_people(event_id=current_event.id) if hasattr(store, "list_people") else []

            total_planned = current_event.budget or 0.0
            total_committed = sum(a.contracted_amount or a.quoted_amount or 0.0 for a in assignments)
            total_paid = sum(p.amount for p in payments if p.status == PaymentStatus.PAID)
            total_unpaid = sum(p.amount for p in payments if p.status in [PaymentStatus.PENDING, PaymentStatus.OVERDUE])
            remaining_budget = max(0.0, total_planned - total_committed)

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Planned Budget", f"₹{total_planned:,.0f}")
            m2.metric("Committed to Vendors", f"₹{total_committed:,.0f}", f"{((total_committed/total_planned)*100 if total_planned else 0):.0f}% used")
            m3.metric("Paid Out", f"₹{total_paid:,.0f}")
            m4.metric("Remaining Buffer", f"₹{remaining_budget:,.0f}")

            # Sub-sections
            tab_vendors, tab_people, tab_timeline, tab_tasks, tab_payments, tab_assign = st.tabs([
                f"👥 Vendor Team ({len(assignments)})",
                f"🧑‍🤝‍🧑 People ({len(people)})",
                f"🕒 Timeline ({len(timeline_items)})",
                f"✅ Checklists & Tasks ({len(tasks)})",
                f"💳 Payments ({len(payments)})",
                "➕ Assign Vendor",
            ])

            # Tab 1: Vendor Team
            with tab_vendors:
                if not assignments:
                    st.info("No vendors assigned to this event yet. Use the 'Assign Vendor' tab.")
                else:
                    for asg in assignments:
                        v = store.get_vendor(asg.vendor_id)
                        v_name = v.name if v else asg.vendor_id
                        v_cat = v.category.value if v and hasattr(v.category, "value") else "vendor"
                        with st.container(border=True):
                            c_v1, c_v2, c_v3 = st.columns([2, 1, 1])
                            c_v1.markdown(f"**{v_name}** ({v_cat.title()})")
                            c_v1.caption(f"Role: {asg.role or 'Vendor'}")
                            
                            cost = asg.contracted_amount or asg.quoted_amount or 0.0
                            is_contracted = asg.contracted_amount is not None
                            c_v2.markdown(f"**₹{cost:,.0f}** ({'Contracted' if is_contracted else 'Quoted'})")

                            curr_asg_st = asg.status.value if isinstance(asg.status, AssignmentStatus) else str(asg.status)
                            asg_options = [s.value for s in AssignmentStatus]
                            new_asg_st = c_v3.selectbox(
                                "Status",
                                asg_options,
                                index=asg_options.index(curr_asg_st) if curr_asg_st in asg_options else 0,
                                key=f"asg_st_{asg.id}",
                            )
                            if new_asg_st != curr_asg_st:
                                store.update_assignment_status(asg.id, AssignmentStatus(new_asg_st))
                                st.toast(f"Assignment status updated to {new_asg_st}!")
                                st.rerun()

            # Tab: People on this event, with minor and withdrawn badges (COP-100 / COP-121)
            with tab_people:
                if not people:
                    st.info("No clients, guests or vendor contacts recorded for this event. "
                            "Add them in Settings → Privacy centre → People and guardians.")
                for person in people:
                    role = person.role.value if hasattr(person.role, "value") else str(person.role)
                    st.markdown(f"**{minors.label(person)}** · {role.replace('_', ' ')}")
                    if person.is_minor and person.guardian_name:
                        st.caption(f"Guardian: {person.guardian_name}")

            # Tab 2: Timeline / Run of Show (COP-78)
            with tab_timeline:
                st.markdown("**Run of Show (sorted by time)**")
                all_vendors_tl = store.list_vendors()
                vendor_lookup = {v.id: v for v in all_vendors_tl}

                if not timeline_items:
                    st.info("No run-of-show items yet. Add your first timeline item below.")
                else:
                    for it in timeline_items:
                        vendor_obj = vendor_lookup.get(it.vendor_id) if it.vendor_id else None
                        vendor_name = vendor_obj.name if vendor_obj else None
                        with st.container(border=True):
                            st.markdown(f"**{it.time}** · {it.title}")
                            meta_parts = []
                            if vendor_name:
                                meta_parts.append(f"🤝 {vendor_name}")
                            if it.call_time:
                                meta_parts.append(f"⏰ Call time: **{it.call_time}**")
                            for minor_name in minors.minors_named_in(f"{it.title} {it.notes or ''}", people):
                                meta_parts.append(f"{minors.MINOR_BADGE}: {minor_name}")
                            if meta_parts:
                                st.caption(" · ".join(meta_parts))
                            if it.notes:
                                st.caption(f"📝 {it.notes}")

                            with st.expander("Move / Edit / Remove", expanded=False):
                                with st.form(f"edit_tl_{it.id}"):
                                    col_ed1, col_ed2 = st.columns(2)
                                    new_time = col_ed1.text_input("Time (HH:MM)", value=it.time, key=f"tlt_{it.id}")
                                    new_call = col_ed2.text_input("Call time (HH:MM)", value=it.call_time or "", key=f"tlc_{it.id}")
                                    col_btn1, col_btn2 = st.columns(2)
                                    save_tl = col_btn1.form_submit_button("Update Time", type="primary")
                                    del_tl = col_btn2.form_submit_button("Delete Item")
                                    if save_tl:
                                        store.update_timeline_item(it.id, {
                                            "time": new_time.strip() or it.time,
                                            "call_time": new_call.strip() or None,
                                        })
                                        st.rerun()
                                    if del_tl:
                                        store.delete_timeline_item(it.id)
                                        st.rerun()

                # Add timeline item form (stacks cleanly at 375px)
                with st.expander("➕ Add Timeline Item", expanded=False):
                    with st.form(f"add_tl_form_{current_event.id}", clear_on_submit=True):
                        c_tl1, c_tl2 = st.columns(2)
                        tl_time = c_tl1.text_input("Time (HH:MM)*", value="18:00", placeholder="e.g. 18:00")
                        tl_call = c_tl2.text_input("Vendor Call Time (HH:MM)", placeholder="e.g. 16:00")
                        tl_title = st.text_input("Item Title*", placeholder="e.g. Baraat arrival / Cocktail service")
                        v_choices = {"(No vendor)": None}
                        for v in all_vendors_tl:
                            v_choices[f"{v.name} ({v.category.value.title()})"] = v.id
                        chosen_tl_v = st.selectbox("Vendor (optional)", options=list(v_choices.keys()))
                        tl_notes = st.text_input("Notes (optional)", placeholder="Gate access, AV requirements...")
                        if st.form_submit_button("Add to Timeline", type="primary"):
                            if tl_time.strip() and tl_title.strip():
                                store.create_timeline_item(TimelineItem(
                                    event_id=current_event.id,
                                    time=tl_time.strip(),
                                    title=tl_title.strip(),
                                    vendor_id=v_choices[chosen_tl_v],
                                    call_time=tl_call.strip() or None,
                                    notes=tl_notes.strip() or None,
                                ))
                                st.rerun()
                            else:
                                st.error("Both Time and Item Title are required.")

                # Export Run of Show for One Vendor
                st.divider()
                st.markdown("**📤 Export Vendor Run of Show (copyable text)**")
                tl_vendor_ids = sorted({it.vendor_id for it in timeline_items if it.vendor_id})
                assigned_vendor_ids = sorted({a.vendor_id for a in assignments if a.vendor_id})
                export_vids = list(dict.fromkeys(tl_vendor_ids + assigned_vendor_ids))
                if not export_vids:
                    st.caption("Assign or link a vendor to a timeline item to export their call sheet.")
                else:
                    exp_map = {
                        (vendor_lookup[vid].name if vid in vendor_lookup else vid): vid
                        for vid in export_vids
                    }
                    sel_exp_name = st.selectbox("Select vendor to export", options=list(exp_map.keys()), key=f"exp_sel_{current_event.id}")
                    export_text = store.export_vendor_run_of_show(current_event.id, exp_map[sel_exp_name])
                    st.code(export_text, language=None)

            # Tab 3: Tasks Checklist
            with tab_tasks:
                col_tk1, col_tk2 = st.columns([2, 1])
                with col_tk1:
                    if not tasks:
                        st.caption("No checklist tasks created yet.")
                    else:
                        for t in tasks:
                            checked = st.checkbox(
                                f"{t.title} (Due: {t.due_date or 'No date'})",
                                value=t.is_done,
                                key=f"task_{t.id}",
                            )
                            if checked != t.is_done:
                                store.set_task_done(t.id, checked)
                                st.rerun()

                with col_tk2:
                    with st.form(f"add_task_form_{current_event.id}", clear_on_submit=True):
                        st.markdown("**Add Task Item**")
                        t_title = st.text_input("Task Title")
                        t_due = st.date_input("Due Date", value=current_event.event_date or date.today())
                        if st.form_submit_button("Add Task", type="primary"):
                            if t_title.strip():
                                store.create_task(Task(
                                    event_id=current_event.id,
                                    title=t_title.strip(),
                                    due_date=t_due,
                                ))
                                st.rerun()

            # Tab 4: Payments
            with tab_payments:
                if not payments:
                    st.caption("No payment schedules created for this event.")
                else:
                    pay_rows = []
                    for p in payments:
                        asg = store.get_assignment(p.assignment_id) if p.assignment_id else None
                        v = store.get_vendor(asg.vendor_id) if asg else None
                        pay_rows.append({
                            "Vendor": v.name if v else "General",
                            "Amount": f"₹{p.amount:,.0f}",
                            "Due Date": str(p.due_date) if p.due_date else "—",
                            "Status": p.status.value,
                            "Notes": p.notes or "—",
                        })
                    st.dataframe(pay_rows, use_container_width=True, hide_index=True)

            # Tab 4: Assign Vendor Modal
            with tab_assign:
                all_vendors = store.list_vendors()
                if not all_vendors:
                    st.info("No vendors in the directory. Add vendors on the Vendors page first.")
                else:
                    with st.form("assign_vendor_form", clear_on_submit=True):
                        st.subheader("Assign Vendor to this Event")
                        vendor_map = {f"{v.name} ({v.category.value.title()})": v.id for v in all_vendors}
                        chosen_v_label = st.selectbox("Select Vendor*", options=list(vendor_map.keys()))
                        chosen_vid = vendor_map[chosen_v_label]

                        col_as1, col_as2 = st.columns(2)
                        asg_role = col_as1.text_input("Role Description", placeholder="e.g. Lead Caterer / Live Chaat Station")
                        asg_quoted = col_as2.number_input("Quoted Amount (₹)", min_value=0.0, step=10000.0)

                        col_as3, col_as4 = st.columns(2)
                        asg_contracted = col_as3.number_input("Contracted Amount (₹, optional)", min_value=0.0, step=10000.0)
                        asg_init_st = col_as4.selectbox("Contract Status", [s.value for s in AssignmentStatus], index=1)

                        if st.form_submit_button("Confirm Assignment", type="primary"):
                            store.create_assignment(Assignment(
                                event_id=current_event.id,
                                vendor_id=chosen_vid,
                                role=asg_role.strip() if asg_role else None,
                                quoted_amount=float(asg_quoted) if asg_quoted > 0 else None,
                                contracted_amount=float(asg_contracted) if asg_contracted > 0 else None,
                                status=AssignmentStatus(asg_init_st),
                            ))
                            st.success(f"Assigned vendor to {current_event.title}!")
                            st.rerun()

# ---------------------------------------------------------------- 3. SUMMARY TABLE VIEW
else:
    st.subheader("All Events Summary")
    if not all_events:
        st.info("No events found.")
    else:
        table_rows = []
        for e in all_events:
            asgs = store.list_assignments(event_id=e.id)
            comm = sum(a.contracted_amount or a.quoted_amount or 0.0 for a in asgs)
            table_rows.append({
                "Event": e.title,
                "Type": e.event_type.title(),
                "Date": str(e.event_date) if e.event_date else "TBD",
                "Venue": e.venue or "TBD",
                "Stage": e.status.value,
                "Budget": f"₹{e.budget:,.0f}" if e.budget else "—",
                "Committed": f"₹{comm:,.0f}",
                "Vendors": len(asgs),
            })
        st.dataframe(table_rows, use_container_width=True, hide_index=True)

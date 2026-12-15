"""Vendor Directory & Vendor Detail Page (COP-69 / U-12).

Provides:
- Searchable vendor directory filterable by category, rating, and search query.
- Vendor detail cards showing contact info, category custom fields, events worked,
  and payment histories.
- Quick "Assign to Event" action from within the vendor card.
- Add New Vendor modal with dynamic category-specific specifications.
- Mobile-responsive layout.
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import get_workspace_store, render_sidebar_status
from core.workspace.models import (
    Assignment,
    AssignmentStatus,
    PaymentStatus,
    Vendor,
    VendorCategory,
)

render_sidebar_status()

store = get_workspace_store()

st.title("🤝 Vendor Directory")
st.caption("Manage vetted caterers, venues, florists, photographers, and assign them to client events.")

all_vendors = store.list_vendors()
all_events = store.list_events()

# ---------------------------------------------------------------- Summary Metrics
col_m1, col_m2, col_m3, col_m4 = st.columns(4)
total_assignments = store.list_assignments()
total_payments = store.list_payments()
total_paid_out = sum(p.amount for p in total_payments if p.status == PaymentStatus.PAID)
categories_in_use = len(set(v.category.value if hasattr(v.category, "value") else str(v.category) for v in all_vendors))

col_m1.metric("Total Vendors", len(all_vendors))
col_m2.metric("Categories", categories_in_use)
col_m3.metric("Active Assignments", len(total_assignments))
col_m4.metric("Total Paid to Vendors", f"₹{total_paid_out:,.0f}")

st.write("")

# ---------------------------------------------------------------- Add New Vendor Expander
with st.expander("➕ Add New Vendor", expanded=False):
    with st.form("new_vendor_form", clear_on_submit=True):
        st.subheader("Vendor Profile")
        col_nv1, col_nv2 = st.columns([2, 1])
        v_name = col_nv1.text_input("Vendor Business Name*", placeholder="e.g. Cinnamon Spice Banquets")
        v_category = col_nv2.selectbox("Service Category*", [c.value for c in VendorCategory], index=1)

        col_c1, col_c2, col_c3 = st.columns(3)
        c_name = col_c1.text_input("Contact Person", placeholder="e.g. Chef Sanjay Kapoor")
        email = col_c2.text_input("Email", placeholder="contact@cinnamonspice.in")
        phone = col_c3.text_input("Phone", placeholder="+91 98200 12345")

        col_r1, col_r2 = st.columns([1, 2])
        rating = col_r1.number_input("Rating (1.0 - 5.0)", min_value=1.0, max_value=5.0, value=4.8, step=0.1)
        notes = col_r2.text_input("Notes / Speciality", placeholder="e.g. Experiential dessert bars, luxury weddings")

        # Category-Specific Custom Fields
        st.markdown("**Category Specifications (Custom Fields)**")
        custom_fields = {}
        if v_category == "catering":
            cf1, cf2 = st.columns(2)
            custom_fields["per_plate_price"] = cf1.number_input("Per Plate Price (₹)", min_value=0, value=1400, step=50)
            custom_fields["dietary"] = cf2.selectbox("Dietary Speciality", ["Veg & Non-Veg", "Pure Vegetarian", "Jain Dedicated", "Global Fusion"])
        elif v_category == "venue":
            cf1, cf2 = st.columns(2)
            custom_fields["capacity"] = cf1.number_input("Guest Capacity", min_value=10, value=500, step=25)
            custom_fields["curfew"] = cf2.text_input("Noise / DJ Curfew", value="11:00 PM")
        elif v_category in ["photography", "videography"]:
            cf1, cf2 = st.columns(2)
            custom_fields["deliverables"] = cf1.text_input("Deliverables Summary", value="400 Photos + 5min Highlights")
            custom_fields["drone_included"] = cf2.checkbox("Drone Cinematography Included", value=True)
        elif v_category == "music_dj":
            cf1, cf2 = st.columns(2)
            custom_fields["sound_included"] = cf1.checkbox("Sound Rig & Mic Included", value=True)
            custom_fields["overtime_rate"] = cf2.number_input("Overtime Rate (₹/hr)", min_value=0, value=10000, step=1000)

        if st.form_submit_button("Save Vendor", type="primary"):
            if not v_name.strip():
                st.error("Vendor business name is required.")
            else:
                new_v = Vendor(
                    name=v_name.strip(),
                    category=VendorCategory(v_category),
                    contact_name=c_name.strip() if c_name else None,
                    email=email.strip() if email else None,
                    phone=phone.strip() if phone else None,
                    rating=float(rating),
                    notes=notes.strip() if notes else None,
                    custom_fields=custom_fields if custom_fields else None,
                )
                created_v = store.create_vendor(new_v)
                st.success(f"Added {created_v.name} to the directory!")
                st.rerun()

# ---------------------------------------------------------------- Search & Filter Bar
st.divider()
col_s1, col_s2, col_s3 = st.columns([2, 1, 1])
search_q = col_s1.text_input("🔍 Search vendors by name or contact", placeholder="Type name, chef, DJ...")
cat_filter = col_s2.selectbox("Filter Category", ["All Categories"] + [c.value.title() for c in VendorCategory])
min_rating = col_s3.selectbox("Rating Filter", ["All Ratings", "⭐ 4.5+", "⭐ 4.8+", "⭐ 5.0"])

# Apply filters
filtered_vendors = all_vendors
if search_q.strip():
    q_low = search_q.strip().lower()
    filtered_vendors = [
        v for v in filtered_vendors
        if q_low in v.name.lower() or (v.contact_name and q_low in v.contact_name.lower()) or (v.notes and q_low in v.notes.lower())
    ]

if cat_filter != "All Categories":
    target_cat = cat_filter.lower().replace(" ", "_")
    filtered_vendors = [
        v for v in filtered_vendors
        if (v.category.value if hasattr(v.category, "value") else str(v.category)) == target_cat
    ]

if min_rating != "All Ratings":
    min_val = float(min_rating.replace("⭐ ", "").replace("+", ""))
    filtered_vendors = [v for v in filtered_vendors if (v.rating or 0.0) >= min_val]

st.markdown(f"**Showing {len(filtered_vendors)} vendor(s)**")

if not all_vendors:
    st.info("No vendors yet. Add your first one under ➕ Add New Vendor above.")
elif not filtered_vendors:
    st.info("No vendors match your search filters.")
else:
    for vendor in filtered_vendors:
        v_cat_str = vendor.category.value if hasattr(vendor.category, "value") else str(vendor.category)
        with st.container(border=True):
            # Top card row
            col_v1, col_v2 = st.columns([3, 1])
            with col_v1:
                st.markdown(f"### {vendor.name}")
                st.caption(f"🏷️ **{v_cat_str.replace('_', ' ').title()}** · Contact: {vendor.contact_name or '—'} · 📞 {vendor.phone or '—'} · ✉️ {vendor.email or '—'}")
                if vendor.notes:
                    st.caption(f"📝 {vendor.notes}")

            with col_v2:
                if vendor.rating:
                    st.markdown(f"### ⭐ {vendor.rating:.1f} / 5.0")
                else:
                    st.caption("No rating yet")

            # Custom fields pills
            if vendor.custom_fields:
                spec_items = []
                for k, val in vendor.custom_fields.items():
                    label = k.replace("_", " ").title()
                    if isinstance(val, bool):
                        spec_items.append(f"✓ {label}" if val else f"✗ {label}")
                    elif isinstance(val, (int, float)) and "price" in k:
                        spec_items.append(f"{label}: ₹{val:,.0f}")
                    else:
                        spec_items.append(f"{label}: {val}")
                st.info(" · ".join(spec_items))

            # Assignments & Events Worked
            v_assignments = store.list_assignments(vendor_id=vendor.id)
            if v_assignments:
                st.markdown("**Assigned Celebrations & Contracts:**")
                asg_rows = []
                for a in v_assignments:
                    evt = store.get_event(a.event_id)
                    evt_title = evt.title if evt else a.event_id
                    cost = a.contracted_amount or a.quoted_amount or 0.0
                    asg_rows.append({
                        "Event": evt_title,
                        "Role": a.role or "Vendor",
                        "Quoted / Contracted": f"₹{cost:,.0f}",
                        "Status": a.status.value,
                    })
                st.dataframe(asg_rows, use_container_width=True, hide_index=True)
            else:
                st.caption("No active event assignments yet.")

            # Quick "Assign to Event" Form directly on card
            if all_events:
                with st.expander(f"➕ Assign {vendor.name} to an Event", expanded=False):
                    with st.form(f"assign_from_v_{vendor.id}", clear_on_submit=True):
                        evt_choices = {f"{e.title} ({e.event_date or 'TBD'})": e.id for e in all_events}
                        chosen_evt_label = st.selectbox("Celebration / Event*", options=list(evt_choices.keys()), key=f"sel_evt_{vendor.id}")
                        chosen_eid = evt_choices[chosen_evt_label]

                        col_qa1, col_qa2 = st.columns(2)
                        asg_role = col_qa1.text_input("Role / Service Scope", placeholder=f"e.g. Lead {v_cat_str.title()}", key=f"role_{vendor.id}")
                        asg_amount = col_qa2.number_input("Quoted Amount (₹)", min_value=0.0, step=10000.0, key=f"amt_{vendor.id}")

                        col_qa3, col_qa4 = st.columns(2)
                        asg_contracted = col_qa3.number_input("Contracted Amount (₹, optional)", min_value=0.0, step=10000.0, key=f"ct_{vendor.id}")
                        asg_st = col_qa4.selectbox("Status", [s.value for s in AssignmentStatus], index=1, key=f"st_{vendor.id}")

                        if st.form_submit_button("Confirm Assignment", type="primary"):
                            store.create_assignment(Assignment(
                                event_id=chosen_eid,
                                vendor_id=vendor.id,
                                role=asg_role.strip() if asg_role else None,
                                quoted_amount=float(asg_amount) if asg_amount > 0 else None,
                                contracted_amount=float(asg_contracted) if asg_contracted > 0 else None,
                                status=AssignmentStatus(asg_st),
                            ))
                            st.success(f"Assigned {vendor.name} to {chosen_evt_label}!")
                            st.rerun()

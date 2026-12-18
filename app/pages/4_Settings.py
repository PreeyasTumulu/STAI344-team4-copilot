"""Settings page — models, connections, privacy centre, appearance, and account (COP-48 / COP-72 / COP-82 / COP-108)."""
import json
from datetime import datetime
import os
import sys
from pathlib import Path

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.profile import load_profile, save_profile
from app.components.resources import get_client, get_workspace_store, render_sidebar_status, selected_model
from app.components.theme import ACCENTS
from core.config import get_settings, load_cloud_config, load_model_roles
from core.privacy import disk_encryption
from core.privacy import minors
from core.privacy import retention
from core.privacy import subject
from core.privacy.notice import LANGUAGES, NoticeRegister, missing_fields, notice_pdf, notice_text
from core.privacy import egress, ollama_exposure
from core.voice import stt
from core.workspace.models import ConsentSource, Person, PersonRole

render_sidebar_status()

settings = get_settings()
roles = load_model_roles()
cloud = load_cloud_config()
profile = load_profile()

st.title("⚙️ Settings")
st.caption("Models, cloud access, connections, and appearance. Keys live in `.env` only.")

# ---- Local models -----------------------------------------------------------------
with st.container(border=True):
    st.subheader("Local models")

    candidates = []
    for role_name in ("chat", "fast"):
        role = roles.get(role_name)
        if role:
            candidates.append(role.model)
            if role.fallback_model:
                candidates.append(role.fallback_model)
    try:
        for m in get_client().check_health().get("available_models", []):
            candidates.append(m)
    except Exception:
        pass
    candidates.append(settings.ollama_model)
    candidates.append(selected_model())
    options = list(dict.fromkeys([c for c in candidates if c]))

    index = options.index(selected_model()) if selected_model() in options else 0
    st.selectbox(
        "Chat model", options, index=index, key="selected_model",
        help="From config/models.yaml plus any models pulled in Ollama. Persists for this session.",
    )
    st.button(
        "Reset to default",
        on_click=lambda: st.session_state.update(selected_model=settings.ollama_model),
        help=f"Back to the configured default (`{settings.ollama_model}`).",
    )
    st.caption(
        f"Fast role `{settings.ollama_fast_model}` · Embeddings `{settings.ollama_embed_model}` "
        "— configured in `config/models.yaml`."
    )
    # COP-92: Ollama has no password, so warn if it is not limited to this laptop.
    # Cached for a minute: Streamlit reruns the page on every click, and the check runs a command.
    for _warning in st.cache_data(ttl=60, show_spinner=False)(ollama_exposure.check)(settings.ollama_base_url):
        st.warning(_warning)

# ---- Cloud models -----------------------------------------------------------------
key_present = {
    "groq": settings.groq_api_key is not None,
    "openrouter": settings.openrouter_api_key is not None,
}

with st.container(border=True):
    st.subheader("Cloud models")
    st.toggle(
        "Use cloud models (Groq / OpenRouter)", value=False, key="cloud_enabled_session",
        help="Session-only preview. The authoritative switch is CLOUD_ENABLED in .env.",
    )

    if st.session_state.get("cloud_enabled_session"):
        st.warning("⚠️ Prompts will be sent to a cloud provider — they leave this machine.")
        active = next((p for p in ("groq", "openrouter") if key_present[p]), None)
        if active:
            st.info(f"Active provider: **{active.title()}** · model `{cloud.providers[active].model}`")
        else:
            st.error("No cloud key is set. Add GROQ_API_KEY or OPENROUTER_API_KEY to `.env`.")
    else:
        st.caption("Off by default. Local Ollama is used for every request.")

    st.markdown("**API keys** — presence only, values are never shown:")
    for provider, env_var in (("groq", "GROQ_API_KEY"), ("openrouter", "OPENROUTER_API_KEY")):
        mark = "✅ set" if key_present[provider] else "❌ not set"
        st.markdown(f"- `{env_var}` · {mark}")
    st.caption("This toggle is session-only. For a permanent default set `CLOUD_ENABLED=true` in `.env`.")

# ---- Connections (COP-72) ---------------------------------------------------------
_GOOGLE_DATA_DIR = Path(_ROOT) / "data" / "google"
_TOKENS = {"calendar": _GOOGLE_DATA_DIR / "token.json", "gmail": _GOOGLE_DATA_DIR / "token_gmail.json"}
_EGRESS_LOG = Path(_ROOT) / "data" / "egress_log.jsonl"


def _disconnect(name: str) -> str:
    """Revoke the token at Google, delete it, then delete the local mail or calendar copy (COP-106)."""
    from core.integrations import gmail_inbox, google_auth, google_calendar
    revoked = google_auth.revoke(name, _TOKENS[name])
    google_auth.delete(name, _TOKENS[name])
    gone = (gmail_inbox if name == "gmail" else google_calendar).delete_local_copy(get_workspace_store())
    what = "emails" if name == "gmail" else "calendar entries"
    return (f"Disconnected. {gone} local {what} deleted. "
            + ("Google confirmed the token is cancelled." if revoked else
               "Google could not be reached to cancel the token; remove Bicholia at myaccount.google.com/permissions."))


with st.container(border=True):
    st.subheader("Connections")
    st.caption("OAuth tokens are kept in your operating system's keyring and never leave this machine.")
    from core.integrations import google_auth

    columns = st.columns(2)
    for col, name, label, module in ((columns[0], "calendar", "📅 Google Calendar", "google_calendar"),
                                     (columns[1], "gmail", "📧 Gmail", "gmail_inbox")):
        with col:
            st.markdown(f"**{label}**")
            if google_auth.exists(name, _TOKENS[name]):
                st.success("Connected")
                what = "all emails copied from Gmail" if name == "gmail" else "all calendar entries copied from Google"
                if st.checkbox(f"I understand this deletes {what} from this laptop", key=f"sure_{name}"):
                    if st.button(f"Disconnect {name.title()}", key=f"disc_{name}"):
                        try:
                            st.session_state[f"disc_msg_{name}"] = _disconnect(name)
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))
            else:
                st.info("Not connected")
                st.caption(f"Run `python -m core.integrations.{module}` to authorise.")
                if st.session_state.get(f"disc_msg_{name}"):
                    st.success(st.session_state.pop(f"disc_msg_{name}"))

    st.divider()
    st.markdown("**Egress audit log**")
    try:
        st.page_link("pages/7_Traces.py", label="Open Traces: answers and outside calls, by event and connector",
                     icon="🔎")
    except Exception:  # the page runs on its own (AppTest), outside st.navigation
        st.caption("See the Traces page for answers and outside calls, by event and connector.")
    if _EGRESS_LOG.exists():
        log_lines = _EGRESS_LOG.read_text().strip().splitlines()
        st.caption(f"`{_EGRESS_LOG}` · {len(log_lines)} entries")
        with st.expander("Show last 10 entries"):
            for line in log_lines[-10:][::-1]:
                st.code(line, language="json")
    else:
        st.caption("No external calls logged yet.")

# ==== Privacy centre (COP-108, DPDP Act 2023) =====================================
# One place for what the planner owes their clients under the DPDP Act: how long data is kept,
# the notice they share, whether the laptop protects it, and where the records are.
st.divider()
st.header("🔒 Privacy centre")
st.caption("What you owe your clients under the DPDP Act 2023, in one place: how long their data "
           "is kept, the notice you share with them, how this laptop protects it, and your records.")

# ---- Data retention (COP-97, DPDP s8(7)) ------------------------------------------
with st.container(border=True):
    st.subheader("Data retention")
    st.caption("After an event, its personal data has served its purpose. Bicholia erases the event "
               "(tasks, payments, notes, timeline, documents, and the client if no other event uses them) "
               "this many days after the event date. Checked every time the app starts.")
    st.caption("Original PDFs outside Bicholia's data folder are not deleted: Bicholia forgets what it "
               "read from them, but the files stay where you keep them. Delete those yourself.")
    _labels = {d: (f"{d} days after the event" if d else "Never delete") for d in retention.CHOICES}
    _current = retention.get_days()
    _options = retention.CHOICES if _current in retention.CHOICES else [_current, *retention.CHOICES]
    _choice = st.selectbox("Delete event data", _options, index=_options.index(_current),
                           format_func=lambda d: _labels.get(d, f"{d} days after the event"))
    if _choice is None:
        st.warning("Keeping clients' data forever goes against the DPDP Act: erase it once the event "
                   "is over and the client no longer needs you. Choose a period unless you have a reason.")
    if _choice != _current:
        retention.set_days(_choice)
        st.success("Saved. It applies at the next start, or now with the button below.")
    st.caption("Question text in traces is cleared after the same period. Egress-log lines are kept for "
               "one year (for investigating a breach), then dropped.")
    if st.button("Run clean-up now"):
        report = retention.run_cleanup()
        st.info(f"Erased {report['events_erased']} event(s) and {report['documents_erased']} document(s); "
                f"cleared {report['trace_texts_cleared']} trace question(s); "
                f"dropped {report['egress_lines_dropped']} egress line(s).")
    _runs = retention.read_log(limit=5)
    if _runs:
        with st.expander("Last clean-ups (counts only, no names)"):
            for run in _runs[::-1]:
                st.code(json.dumps(run), language="json")

# ---- Client privacy notice (COP-109) ---------------------------------------------
with st.container(border=True):
    st.subheader("Client privacy notice")
    st.caption(
        "Share this notice with each client before you collect their details (DPDP Act 2023, s5). "
        "It names your grievance contact, who handles requests to withdraw consent, erase data "
        "or complain."
    )
    with st.form("privacy_contact_form"):
        business_name = st.text_input("Business name", value=profile.get("business_name", ""),
                                      key="settings_business_name")
        grievance_name = st.text_input("Grievance contact name", value=profile.get("grievance_name", ""),
                                       key="settings_grievance_name")
        col_e, col_p = st.columns(2)
        grievance_email = col_e.text_input("Grievance contact email",
                                           value=profile.get("grievance_email", ""),
                                           key="settings_grievance_email")
        grievance_phone = col_p.text_input("Grievance contact phone",
                                           value=profile.get("grievance_phone", ""),
                                           key="settings_grievance_phone")
        if st.form_submit_button("Save contact"):
            contact = {
                "business_name": business_name.strip(),
                "grievance_name": grievance_name.strip(),
                "grievance_email": grievance_email.strip(),
                "grievance_phone": grievance_phone.strip(),
            }
            missing = missing_fields(contact)
            if missing:
                st.error("The notice still needs: " + ", ".join(missing) + ".")
            else:
                profile = save_profile(contact)
                st.success("Contact saved.")

    missing = missing_fields(profile)
    _live_profile = {**profile, "retention_days": retention.get_days()}  # states the setting above
    if missing:
        st.warning("Add these to show your clients' privacy notice: " + ", ".join(missing) + ".")
    else:
        entry = NoticeRegister().record(_live_profile)
        lang = st.radio(
            "Language", list(LANGUAGES), format_func=lambda code: LANGUAGES[code],
            horizontal=True, key="notice_lang",
        )
        st.caption(f"Notice version {entry['version']} (recorded {entry['recorded_at']}). "
                   "Consent records point to this version.")
        st.code(notice_text(_live_profile, lang), language=None, wrap_lines=True)
        st.download_button(
            "Download PDF", data=notice_pdf(_live_profile, lang),
            file_name=f"privacy-notice-{lang}-{entry['version']}.pdf",
            mime="application/pdf", key="notice_pdf",
        )

# ---- People and guardians (COP-121, DPDP s9) --------------------------------------
_CONSENT_SOURCES = {"form": "Signed form", "email": "Email", "verbal": "Said so (verbal)", "other": "Other"}
with st.container(border=True):
    st.subheader("People and guardians")
    st.caption("Children's details need a parent's or guardian's consent (DPDP Act 2023, s9). "
               "A minor is saved only with a guardian and the date and way that guardian agreed. "
               "A minor's name never goes to a cloud AI: Bicholia stops the call.")
    _ws = get_workspace_store()
    _events = {e.id: e.title for e in _ws.list_events()}
    _event_pick = st.selectbox("Event", [None, *_events], key="people_event",
                               format_func=lambda e: "All events" if e is None else _events.get(e, e))
    _people = _ws.list_people(event_id=_event_pick) if hasattr(_ws, "list_people") else []
    if not _people:
        st.info("No one in the register for this event yet. Add a client, guest or vendor contact below.")
    for _p in _people:
        _line = f"**{minors.label(_p)}** · {_p.role.value.replace('_', ' ')}"
        if _p.event_id and _event_pick is None:
            _line += f" · {_events.get(_p.event_id, _p.event_id)}"
        st.markdown(_line)
        _consent = ("consent " + _p.consent_given_at.strftime("%d %b %Y")) if _p.consent_given_at else "no consent recorded"
        _notice = ("notice " + _p.notice_given_at.strftime("%d %b %Y")) if _p.notice_given_at else "no notice recorded"
        _extra = f" · guardian: {_p.guardian_name}" if _p.is_minor and _p.guardian_name else ""
        st.caption(f"{_consent} · {_notice}{_extra}")
        if minors.problems(_p, _ws):
            st.warning(f"{_p.name} is marked as a minor but still needs: {', '.join(minors.problems(_p, _ws))}.")

    _adults = [p for p in _ws.list_people(include_withdrawn=False) if not p.is_minor] if hasattr(_ws, "list_people") else []
    with st.expander("Add a person", expanded=not _people):
        with st.form("add_person_form", clear_on_submit=False):
            _name = st.text_input("Full name", key="person_name")
            _role = st.selectbox("Role", [r.value for r in PersonRole], index=1, key="person_role",
                                 format_func=lambda r: r.replace("_", " ").capitalize())
            _event = st.selectbox("Event", [None, *_events], key="person_event",
                                  index=([None, *_events].index(_event_pick) if _event_pick in _events else 0),
                                  format_func=lambda e: "No event" if e is None else _events.get(e, e))
            _c1, _c2 = st.columns(2)
            _email = _c1.text_input("Email", key="person_email")
            _phone = _c2.text_input("Phone", key="person_phone")
            _c3, _c4 = st.columns(2)
            _source = _c3.selectbox("Consent given by", [None, *_CONSENT_SOURCES], key="person_consent_source",
                                    format_func=lambda s: "Not yet" if s is None else _CONSENT_SOURCES[s])
            _given = _c4.date_input("Consent date", value=None, key="person_consent_date", format="DD/MM/YYYY")
            _minor = st.checkbox("This person is a minor (under 18)", key="person_is_minor")
            st.caption("For a minor, the consent above is the guardian's. Pick the guardian from the "
                       "register, or type their name and how to reach them.")
            _guardian = st.selectbox("Guardian", [None, *[p.id for p in _adults]], key="person_guardian",
                                     format_func=lambda g: "Someone not in the register" if g is None
                                     else next(p.name for p in _adults if p.id == g))
            _c5, _c6 = st.columns(2)
            _g_name = _c5.text_input("Guardian's name", key="person_guardian_name")
            _g_contact = _c6.text_input("Guardian's phone or email", key="person_guardian_contact")
            if st.form_submit_button("Save person", type="primary"):
                _linked = next((p for p in _adults if p.id == _guardian), None)
                _new = Person(
                    name=" ".join(_name.split()), role=PersonRole(_role), event_id=_event,
                    email=_email.strip() or None, phone=_phone.strip() or None,
                    consent_source=ConsentSource(_source) if _source else None,
                    consent_given_at=datetime.combine(_given, datetime.min.time()) if _given else None,
                    is_minor=_minor,
                    guardian_id=_linked.id if (_minor and _linked) else None,
                    guardian_name=(_linked.name if _linked else _g_name.strip() or None) if _minor else None,
                    guardian_contact=((_linked.email or _linked.phone) if _linked else _g_contact.strip() or None)
                    if _minor else None,
                )
                _missing = ([] if _new.name else ["a name"]) + minors.problems(_new, _ws)
                if _missing:
                    st.error("Not saved. Still needed: " + ", ".join(_missing) + ".")
                else:
                    _ws.create_person(_new)
                    st.success(f"Saved {minors.label(_new)}.")
                    st.rerun()

    # ---- Export and erase one person (COP-108 on COP-101's subject module, DPDP s11 and s12) ----
    _everyone = _ws.list_people(event_id=_event_pick, include_withdrawn=True) if hasattr(_ws, "list_people") else []
    if _everyone:
        with st.expander("Export or erase someone's data"):
            st.caption("A client or guest can ask for a copy of what you hold on them, or ask you to erase "
                       "it (DPDP Act 2023, s11 and s12). Erasing removes them from the register, their "
                       "documents, the search index and the AI history, and can't be undone.")
            _who = st.selectbox("Person", [p.id for p in _everyone], key="subject_person",
                                format_func=lambda pid: next(minors.label(p) for p in _everyone if p.id == pid))
            _picked = next(p for p in _everyone if p.id == _who)
            _slug = "-".join(_picked.name.lower().split()) or _picked.id
            _e1, _e2 = st.columns(2)
            _e1.download_button("Download as JSON", key="subject_export_json", mime="application/json",
                                file_name=f"{_slug}-data.json",
                                data=subject.export_person(_who, store=_ws, fmt="json"))
            _e2.download_button("Download as CSV", key="subject_export_csv", mime="text/csv",
                                file_name=f"{_slug}-data.csv",
                                data=subject.export_person(_who, store=_ws, fmt="csv"))
            _sure = st.checkbox(f"Erase {_picked.name}'s data for good", key="subject_erase_sure")
            if st.button("Erase", key="subject_erase", type="primary", disabled=not _sure):
                _done = subject.erase_person(_who, store=_ws)
                if _done.get("erased"):
                    st.session_state["subject_erased"] = _picked.name
                    st.session_state.pop("subject_erase_sure", None)
                    st.rerun()
                else:
                    st.error(f"{_picked.name} wasn't found, so nothing was erased.")
    if st.session_state.get("subject_erased"):
        st.success(f"Erased {st.session_state.pop('subject_erased')}. Only a count of what was removed "
                   "stays in the erasure log, with no name.")

# ---- Privacy: disk encryption (COP-112, DPDP s8(5)) ---------------------------------
with st.container(border=True):
    st.subheader("Disk encryption")
    st.caption("Bicholia does not encrypt its own files. It relies on this laptop's disk encryption, "
               "so that a stolen laptop does not give away your clients' data.")
    _disk = st.cache_data(ttl=300, show_spinner=False)(disk_encryption.status)()  # runs a system command
    if _disk == disk_encryption.ON:
        st.success(f"{disk_encryption.name()} is on.")
    elif _disk == disk_encryption.OFF:
        st.warning(f"{disk_encryption.name()} is off. Anyone who takes this laptop can read your clients' "
                   f"data. {disk_encryption.how_to_enable()}")
    else:
        _admin = " The check needs Bicholia to be started as administrator." if sys.platform == "win32" else ""
        st.info(f"Could not check. {disk_encryption.how_to_enable()}{_admin}")

# ---- Records: egress log and breach runbook (COP-108) ----------------------------
_BREACH_RUNBOOK = Path(_ROOT) / "docs" / "breach-response.md"
with st.container(border=True):
    st.subheader("Records")
    st.caption("If a client asks what happened to their data, or something goes wrong, start here.")
    st.caption("Egress log: every call that left this laptop, by event and connector, is on the Traces page.")
    try:
        st.page_link("pages/7_Traces.py", label="Open the egress log", icon="🔎")
    except Exception:  # the page runs on its own (AppTest), outside st.navigation
        pass
    if _BREACH_RUNBOOK.exists():
        with st.expander("Breach-response runbook: what to do if clients' data may have leaked"):
            st.markdown(_BREACH_RUNBOOK.read_text(encoding="utf-8"))
    else:
        st.caption("The breach-response runbook will show here once it is added (COP-98).")
st.divider()

# ---- Vendor Category Custom Fields (COP-69 / U-12) --------------------------------
with st.container(border=True):
    st.subheader("Vendor Category Custom Fields (U-12)")
    st.caption("Define category-specific fields displayed when creating or evaluating vendors.")

    DEFAULT_TEMPLATES = {
        "catering": "per_plate_price (INR), dietary (veg/non-veg/jain), min_guarantee_guests",
        "venue": "guest_capacity, curfew_time, damage_deposit_inr, outside_catering_allowed",
        "photography": "deliverables_summary, drone_coverage, raw_footage_policy",
        "videography": "trailer_length, resolution_4k, delivery_days",
        "music_dj": "sound_setup_included, overtime_hourly_rate, genres",
        "florist": "mandap_included, imported_flowers, setup_start_hours",
        "decor": "theme_palette, lighting_rig, teardown_curfew",
        "hair_makeup": "bridal_hd_makeup, drape_assistance, team_size",
        "invitations": "digital_card, physical_box_card, calligraphy",
        "transport": "fleet_type, hourly_rate, driver_allowance",
        "other": "service_scope, payment_terms",
    }

    if "category_custom_templates" not in st.session_state:
        st.session_state["category_custom_templates"] = DEFAULT_TEMPLATES.copy()

    cat_choice = st.selectbox("Select Vendor Category to Inspect / Configure", list(DEFAULT_TEMPLATES.keys()))
    current_val = st.session_state["category_custom_templates"].get(cat_choice, "")

    new_val = st.text_input(
        f"Custom Specifications for '{cat_choice.title()}'",
        value=current_val,
        help="Comma-separated field names and types.",
    )
    if st.button("Update Category Template"):
        st.session_state["category_custom_templates"][cat_choice] = new_val
        st.success(f"Updated specifications for {cat_choice.title()}!")
        st.rerun()

# ---- Appearance (COP-82) ----------------------------------------------------------
with st.container(border=True):
    st.subheader("Appearance")

    current_accent = st.session_state.get("accent", profile.get("accent", "Marigold"))
    new_accent = st.segmented_control(
        "Accent colour", list(ACCENTS), default=current_accent, key="accent_picker",
    )
    if new_accent and new_accent != current_accent:
        st.session_state["accent"] = new_accent
        save_profile({"accent": new_accent})
        st.rerun()

    st.divider()
    st.markdown("**Dashboard widget order**")
    st.caption("Drag to reorder (shown top-left → bottom-right on Today).")
    _ALL_WIDGETS = ["agenda", "countdowns", "payments", "vendors", "tasks"]
    current_order = st.session_state.get("widget_order", profile.get("widget_order", _ALL_WIDGETS))

    new_order = st.multiselect(
        "Active widgets (order preserved)",
        _ALL_WIDGETS,
        default=[w for w in current_order if w in _ALL_WIDGETS],
        help="Remove a widget to hide it. Add it back to restore.",
    )
    if st.button("Save widget order"):
        st.session_state["widget_order"] = new_order
        save_profile({"widget_order": new_order})
        st.success("Widget order saved.")

# ---- Voice input (COP-125) ---------------------------------------------------------
with st.container(border=True):
    st.subheader("Voice input")
    st.caption("Speak in Chat instead of typing. Your recording is turned into text on this laptop "
               "and is never sent anywhere.")
    voice_status = stt.status()
    if voice_status == "ready":
        st.success("The speech model is on this laptop. Tap 🎙️ in Chat to speak.")
    elif voice_status == "no_engine":
        st.warning("Voice input needs faster-whisper. Run `pip install -r requirements.txt`, then restart.")
    else:
        st.markdown(f"The speech model ({stt.MODEL_NAME}, about {stt.MODEL_SIZE_MB} MB) is downloaded "
                    "once from Hugging Face. The download sends no personal data and is listed in the "
                    "egress log.")
        if st.button("Download the speech model", key="voice_download"):
            try:
                with st.spinner("Downloading the speech model…"):
                    stt.download_model()
            except egress.EgressDenied as exc:
                st.error(f"{exc} To use voice anyway, copy the `whisper-{stt.MODEL_NAME}` folder into "
                         "`data/models/` from a computer that has it.")
            except Exception as exc:  # network or disk trouble; readable, no stack trace
                st.error(f"The download didn't finish ({exc.__class__.__name__}). Check the internet "
                         "connection and try again.")
            else:
                st.success("Done. Tap 🎙️ in Chat to speak.")
                st.rerun()

# ---- Account (COP-82) -------------------------------------------------------------
with st.container(border=True):
    st.subheader("Account")
    name = profile.get("planner_name") or "—"
    st.markdown(f"**Planner name:** {name}")
    st.markdown(f"**Currency:** {profile.get('currency', 'INR')} · **Locale:** {profile.get('locale', 'en-IN')}")
    event_types = ", ".join(profile.get("event_types", []))
    st.markdown(f"**Event types:** {event_types or '—'}")
    st.markdown(f"**Privacy level:** `{profile.get('privacy_level', 'ask')}`")

    st.divider()
    if st.button("Re-run setup wizard", type="secondary"):
        save_profile({"is_onboarded": False})
        st.info("Redirecting to setup…")
        st.rerun()

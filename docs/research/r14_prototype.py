"""R14 / COP-66 — throwaway prototype of the Bicholia shell on Streamlit >= 1.46.

Checks the pieces the redesign depends on, in one file, with fake data:

- ``st.navigation(position="top")`` with function pages (Today, Events, Vendors, Inbox, Chat, Settings)
- an event switcher in the header whose value is readable by every page (``st.session_state``)
- bordered containers as dashboard "widgets" (show/hide + order from session state)
- theme tokens injected as CSS custom properties, with 3 accent presets switchable at runtime
- a privacy pill that is always visible
- phone layout: columns stack below 640 px

Run (needs Streamlit >= 1.46; not the 1.32 pin in requirements.txt):

    streamlit run docs/research/r14_prototype.py

Not production code — COP-67 rebuilds the shell properly in app/.
"""
import datetime as dt

import streamlit as st

st.set_page_config(page_title="Bicholia", page_icon="🪷", layout="wide")

# ---- Theme tokens -------------------------------------------------------------------
# One dict per accent preset. Light/dark base colours come from .streamlit/config.toml
# ([theme.light] / [theme.dark]); the accent is a runtime choice, so it is injected as CSS.
ACCENTS = {
    "Marigold": {"accent": "#D97706", "accent_soft": "#FEF3C7"},
    "Peacock": {"accent": "#0F766E", "accent_soft": "#CCFBF1"},
    "Rani": {"accent": "#BE185D", "accent_soft": "#FCE7F3"},
}
st.session_state.setdefault("accent", "Marigold")
st.session_state.setdefault("widgets", ["agenda", "payments", "countdowns", "vendors"])

tok = ACCENTS[st.session_state.accent]
is_dark = st.context.theme.type == "dark"
st.html(
    f"""
<style>
:root {{
  --bi-accent: {tok["accent"]};
  --bi-accent-soft: {"color-mix(in srgb, " + tok["accent"] + " 22%, transparent)" if is_dark else tok["accent_soft"]};
  --bi-radius: 14px;
  --bi-ok: #15803D;
  --bi-warn: #B45309;
}}
/* bordered containers become cards */
div[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: var(--bi-radius); }}
.bi-pill {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:0.8rem;
           background: var(--bi-accent-soft); color: var(--bi-accent); font-weight:600; }}
.bi-pill.ok {{ color: var(--bi-ok); }}
.bi-pill.warn {{ color: var(--bi-warn); }}
.bi-big {{ font-size: 2rem; font-weight: 700; color: var(--bi-accent); line-height: 1; }}
/* phone: Streamlit already stacks columns < 640 px; tighten side padding only.
   Top padding must stay >= the fixed header (~3.75rem) or the first row hides under it. */
@media (max-width: 640px) {{
  .block-container {{ padding-left: 0.75rem; padding-right: 0.75rem; padding-top: 4rem; }}
}}
</style>
"""
)

# ---- Fake data ----------------------------------------------------------------------
EVENTS = {
    "Mehta wedding · 14 Dec": dt.date(2026, 12, 14),
    "Rao sangeet · 2 Dec": dt.date(2026, 12, 2),
    "Iyer anniversary · 20 Jan": dt.date(2027, 1, 20),
}
TODAY = dt.date(2026, 11, 23)


def header() -> None:
    """Event switcher + privacy pill, rendered at the top of every page."""
    left, right = st.columns([3, 1], vertical_alignment="center")
    with left:
        st.selectbox("Active event", list(EVENTS), key="active_event", label_visibility="collapsed")
    with right:
        pending = st.session_state.get("egress_pending", False)
        cls, text = ("warn", "● External call pending") if pending else ("ok", "● Local")
        st.html(f'<span class="bi-pill {cls}">{text}</span>')


def widget(title: str):
    box = st.container(border=True)
    box.markdown(f"**{title}**")
    return box


def today_page() -> None:
    header()
    st.title("Today")
    renderers = {
        "agenda": lambda: widget("Today's agenda").write("10:00 Florist call · 15:30 Venue walk-through"),
        "payments": lambda: widget("Payments due (7 days)").write("₹45,000 caterer deposit · due 26 Nov"),
        "countdowns": lambda: _countdowns(),
        "vendors": lambda: widget("Vendors awaiting reply").write("Lights & Co (3 days)"),
    }
    order = st.session_state.widgets
    for row_start in range(0, len(order), 2):
        cols = st.columns(2)  # stacks to one column on a phone
        for col, key in zip(cols, order[row_start:row_start + 2]):
            with col:
                renderers[key]()


def _countdowns() -> None:
    box = widget("Event countdowns")
    for name, day in EVENTS.items():
        box.html(f'<span class="bi-big">{(day - TODAY).days}</span> days · {name}')


def placeholder(name: str):
    def _page() -> None:
        header()
        st.title(name)
        st.caption(f"Active event passed to the agent: {st.session_state.active_event}")
    return _page


def settings_page() -> None:
    header()
    st.title("Settings")
    st.segmented_control("Accent", list(ACCENTS), key="accent")
    st.caption("Light / dark follows the ⋮ menu (Settings → Theme), driven by [theme.light] / [theme.dark].")
    st.multiselect("Today widgets (order = shown order)",
                   ["agenda", "payments", "countdowns", "vendors"], key="widgets")
    st.toggle("Simulate a pending external call", key="egress_pending")


pages = [
    # The default page is always served at "/" — a url_path on it is ignored ("/today" 404s).
    st.Page(today_page, title="Today", icon="🗓️", default=True),
    st.Page(placeholder("Events"), title="Events", icon="🎪", url_path="events"),
    st.Page(placeholder("Vendors"), title="Vendors", icon="🤝", url_path="vendors"),
    st.Page(placeholder("Inbox"), title="Inbox", icon="📥", url_path="inbox"),
    st.Page(placeholder("Chat"), title="Chat", icon="💬", url_path="chat"),
    st.Page(settings_page, title="Settings", icon="⚙️", url_path="settings"),
]
st.navigation(pages, position="top").run()

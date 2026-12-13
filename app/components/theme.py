"""Bicholia theme tokens, CSS injection, and the event-switcher header (COP-67)."""
import streamlit as st

ACCENTS: dict[str, dict[str, str]] = {
    "Marigold": {"accent": "#D97706", "accent_soft": "#FEF3C7"},
    "Peacock":  {"accent": "#0F766E", "accent_soft": "#CCFBF1"},
    "Rani":     {"accent": "#BE185D", "accent_soft": "#FCE7F3"},
}

_CSS = """
<style>
:root {{
  --bi-accent:      {accent};
  --bi-accent-soft: {accent_soft};
  --bi-radius: 14px;
  --bi-ok:   #15803D;
  --bi-warn: #B45309;
}}
div[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: var(--bi-radius); }}
.bi-pill {{
  display: inline-block; padding: 2px 10px; border-radius: 999px;
  font-size: 0.8rem; font-weight: 600;
  background: var(--bi-accent-soft); color: var(--bi-accent);
}}
.bi-pill.ok   {{ color: var(--bi-ok); }}
.bi-pill.warn {{ color: var(--bi-warn); }}
.bi-big {{ font-size: 2rem; font-weight: 700; color: var(--bi-accent); line-height: 1; }}
@media (max-width: 640px) {{
  .block-container {{ padding-left: 0.75rem; padding-right: 0.75rem; padding-top: 4rem; }}
}}
</style>
"""


def inject_theme_css(accent: str = "Marigold") -> None:
    tok = ACCENTS.get(accent, ACCENTS["Marigold"])
    is_dark = st.context.theme.type == "dark"
    soft = (
        f"color-mix(in srgb, {tok['accent']} 22%, transparent)"
        if is_dark
        else tok["accent_soft"]
    )
    st.html(_CSS.format(accent=tok["accent"], accent_soft=soft))


def event_id_for_title(events: list, title) -> str | None:
    """The ID of the event the switcher shows (`st.session_state["active_event"]` holds its title),
    or None when nothing matches, e.g. "(no events yet)" or an event that was deleted (COP-91)."""
    return next((e.id for e in events if e.title == title), None)


def active_event_id(events: list) -> str | None:
    """The ID of the event chosen in the header switcher, for pages that pass it on (COP-91)."""
    return event_id_for_title(events, st.session_state.get("active_event"))


def render_event_header(events: list) -> None:
    """Event switcher + privacy pill shown at the top of every content page."""
    left, right = st.columns([3, 1], vertical_alignment="center")
    with left:
        options = [e.title for e in events] if events else ["(no events yet)"]
        # Streamlit drops a widget's state on a page that doesn't draw it, so the choice made on
        # Today would be lost on Chat. Writing it back as plain session state before the widget is
        # drawn keeps it across pages (COP-91). An unknown title falls back to the first event.
        current = st.session_state.get("active_event")
        st.session_state["active_event"] = current if current in options else options[0]
        st.selectbox(
            "Active event", options,
            key="active_event", label_visibility="collapsed",
        )
    with right:
        pending = st.session_state.get("egress_pending", False)
        cls, text = ("warn", "● External call pending") if pending else ("ok", "● Local")
        st.html(f'<span class="bi-pill {cls}">{text}</span>')

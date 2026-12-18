"""Bicholia theme tokens, CSS injection, and the event-switcher header (COP-67)."""
import streamlit as st

# Text colours meet WCAG AA (4.5:1) on their pill background in each mode (COP-122):
# "accent" on "accent_soft" in light mode, "accent_dark" on the dark background in dark mode.
ACCENTS: dict[str, dict[str, str]] = {
    "Marigold": {"accent": "#B45309", "accent_soft": "#FEF3C7", "accent_dark": "#F59E0B"},
    "Peacock":  {"accent": "#0F766E", "accent_soft": "#CCFBF1", "accent_dark": "#2DD4BF"},
    "Rani":     {"accent": "#BE185D", "accent_soft": "#FCE7F3", "accent_dark": "#F472B6"},
}
STATUS = {
    "light": {"ok": "#166534", "warn": "#92400E"},
    "dark":  {"ok": "#4ADE80", "warn": "#FBBF24"},
}

_CSS = """
<style>
:root {{
  --bi-accent:      {accent};
  --bi-accent-soft: {accent_soft};
  --bi-radius: 14px;
  --bi-ok:   {ok};
  --bi-warn: {warn};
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
    accent = tok["accent_dark"] if is_dark else tok["accent"]
    soft = f"color-mix(in srgb, {accent} 18%, transparent)" if is_dark else tok["accent_soft"]
    status = STATUS["dark" if is_dark else "light"]
    st.html(_CSS.format(accent=accent, accent_soft=soft, **status))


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

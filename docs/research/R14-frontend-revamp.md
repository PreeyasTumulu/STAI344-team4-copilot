# R14 – Bicholia frontend revamp: what Streamlit can do

| | |
|---|---|
| **Ticket** | COP-66 |
| **Owner** | Anton |
| **Timebox** | 6 hours (actual so far: ~2 hours; the vote is still to run) |
| **Date** | 23 Nov 2026 |
| **Status** | Draft: capability check done, vote pending (needs COP-70 mock-ups) |

> The UI stays in Streamlit (course stack; the demo must run in the Streamlit UI). This spike
> checks what the redesign can use on a current Streamlit and what it has to work around. The
> three mock-up directions from COP-70 get mapped onto this in §4 when they land in `docs/mockups/`.

## 1. Question

Can Streamlit build the Bicholia shell (COP-67), the Today dashboard (COP-68) and the
Events / Vendors pages (COP-69)? That means top or side navigation, an event switcher, card
widgets, light/dark and accent themes, and a usable phone layout. What do we upgrade to, and
what has to be faked?

## 2. Criteria

1. **Buildable with stock Streamlit.** No custom React components, same as R2.
2. **Phone at 375 px works.** The planner checks Today on their phone over the home network (COP-65).
3. **Themes are real.** Light, dark and 3 accents, chosen in Settings and remembered.
4. **No regressions.** Chat, Documents and the test suite keep working after the upgrade.
5. **Low risk.** Avoid private APIs where we can, and record where we can't.

## 3. What we tested

Everything below was run, not read off the changelog.

- **Upgrade:** Streamlit **1.32.2 → 1.67.0** (latest on PyPI, 23 Nov 2026) in a clean Python 3.12 venv
  with the rest of `requirements.txt` unchanged. `pytest` passes: **150 passed, 1 skipped**.
- **Prototype:** [`r14_prototype.py`](r14_prototype.py), a one-file Bicholia shell with fake data. It has
  6 pages in top navigation, an event switcher, a privacy pill, 4 card widgets, an accent switcher
  and a widget show/hide list.
- **Screenshots:** [`r14/r14_shoot.py`](r14/r14_shoot.py) uses Playwright with the installed Chrome. It
  emulates a real 375 × 812 phone (`is_mobile`, touch, 2× DPR) and forces light/dark colour scheme.
  Plain `chrome --headless --window-size=375,…` is **not** reliable on Windows. Chrome clamps the
  window to a minimum width, so the shot is a crop of a wider page and looks broken when it isn't.

| Desktop, light | Desktop, dark |
|---|---|
| ![](r14/desk_light.png) | ![](r14/desk_dark.png) |

| Phone 375 px, Today (light) | Phone 375 px, Settings (dark) |
|---|---|
| <img src="r14/phone_light.png" width="260"> | <img src="r14/phone_settings_dark.png" width="260"> |

### 3.1 Capability matrix (Streamlit 1.67)

| Need | 1.32 (today) | 1.67 | How / notes |
|---|:--:|:--:|---|
| Pages defined in code, custom titles/icons/URLs | ✗ (`pages/` folder only) | ✓ | `st.navigation([st.Page(...)])`. Pages can be functions or files. |
| Top navigation bar | ✗ | ✓ | `st.navigation(pages, position="top")`. On a phone it collapses into a `»` menu automatically. |
| Grouped sidebar nav | ✗ | ✓ | Pass a dict `{"Plan": [...], "Talk": [...]}` to `st.navigation`. |
| Event switcher shared by all pages | ~ | ✓ | `st.selectbox(key="active_event")` in a `header()` called by every page. The value lives in `st.session_state`. |
| Card widgets | ~ (`border=True` since 1.29) | ✓ | `st.container(border=True)` plus `width`, `height`, `horizontal`, `gap`. Radius comes from `theme.baseRadius`. |
| Light **and** dark palettes in one config | ✗ (one palette) | ✓ | `[theme.light]` and `[theme.dark]` sections. Follows the OS by default; the user can switch in the ⋮ menu. |
| Read the active theme in Python | ✗ | ✓ | `st.context.theme.type == "dark"`. Used to pick dark-safe token values. |
| Fonts, radius, border colour, status colours | ✗ | ✓ | `font`, `headingFont`, `fontFaces`, `baseRadius`, `buttonRadius`, `borderColor`, `greenColor`/`orangeColor`/... |
| Custom CSS tokens | ~ (`st.markdown(unsafe_allow_html)`) | ✓ | `st.html("<style>:root{--bi-accent:…}</style>")`. |
| Segmented control / pills | ✗ | ✓ | `st.segmented_control`, `st.pills`: accent picker, event-status filter. |
| Badges / status chips | ✗ | ✓ | `st.badge`, or our own `.bi-pill` CSS class for the privacy indicator. |
| Modal dialog (confirm, quick capture) | ✗ | ✓ | `@st.dialog`. |
| Refresh one widget without rerunning the page | ✗ | ✓ | `@st.fragment(run_every=...)`, for the morning brief and inbox count. |
| Phone layout | ~ | ✓ | Columns stack below 640 px on their own. The page had no horizontal scroll at 375 px (`scrollWidth == innerWidth`). |
| Drag-and-drop widget reordering | ✗ | ✗ | See §5. |
| Kanban board with drag between columns | ✗ | ✗ | See §5. |
| Per-user accent on native widgets | ✗ | ~ | See §5 (private API). |

## 4. Mapping the COP-70 mock-up directions

**Pending.** `docs/mockups/` is not on `main` yet, and COP-70 is still In Progress (Preeyas). When
the three directions land, each one gets a row here using the matrix above:

| Direction | Nav (top / side) | Today grid | Events board | Phone | Needs a workaround from §5 | Build cost |
|---|---|---|---|---|---|---|
| 1 – _tbd_ | | | | | | |
| 2 – _tbd_ | | | | | | |
| 3 – _tbd_ | | | | | | |

Rule of thumb for the vote: a direction that leans on drag-and-drop or a sidebar that stays open on
a phone costs the most. Everything else in a typical dashboard mock-up is stock 1.67.

## 5. What cannot be built as drawn, and the workaround

| Gap | What we saw | Workaround |
|---|---|---|
| **Accent presets on native widgets** | The CSS token updates at runtime, but Streamlit widgets (multiselect chips, segmented control, primary buttons) keep `primaryColor` from `config.toml`. Measured: chip stayed `rgb(217,119,6)` after switching to Peacock. | `st._config.set_option("theme.primaryColor", hex)` then `st.rerun()` recolours native widgets and survives a reload (tested). **But** it is a private API and **process-wide**: every open browser (laptop and phone) changes together. That's acceptable for a one-user local app. Save the accent in the local profile and apply it once at startup. Fallback if the API breaks: CSS overrides for the 3–4 widget types we use. |
| **Drag-and-drop widget order (COP-68)** | Not in Streamlit. | Show/hide and order with `st.multiselect` (selection order = display order, as in the prototype) or ↑/↓ buttons per widget. Save to the local profile. |
| **Kanban drag between event statuses (COP-69)** | Not in Streamlit. | Board = one column per status (`st.columns(5)`), with a status `st.selectbox` or `st.segmented_control` on each card. On a phone, switch to `st.pills` status filter + list. |
| **Default page URL** | `st.Page(..., url_path="today", default=True)`: `/today` returns "Page not found". The default page is always `/`. | Don't link to the default page by path. Use `st.page_link(page_obj)` or `/`. |
| **Custom CSS can hide content under the header** | Our phone CSS set `padding-top: 0.75rem`, and the event switcher slid under Streamlit's fixed ~60 px header (the element was in the DOM at y = 12, invisible). | Never set `.block-container` top padding below `4rem`. Change only the side padding. |
| **Status colours in dark mode** | The light-mode green/amber on a tinted pill is low contrast on the dark background (see the dark phone shot). | Separate `ok`/`warn` token values for dark (§6). |
| **"Deploy" button in the toolbar** | Shown on every page in dev mode. | `[client] toolbarMode = "minimal"`. |
| **Page files vs `st.navigation`** | Once `st.navigation` is called, the `app/pages/` auto-nav is ignored. | COP-67 moves the entry point to `st.navigation` and lists the existing page files with `st.Page("app/pages/1_Chat.py", ...)`, so Chat and Documents keep working unchanged. |

## 6. Theme tokens (proposed, provisional until the vote)

One source of truth: `app/components/theme.py` holds the token dict. `.streamlit/config.toml` holds
the same base colours for Streamlit's native widgets. The default accent is **Marigold**. If the
vote picks a different palette, only the values change, not the names.

| Token | Light | Dark | Where it goes |
|---|---|---|---|
| `bg` | `#FFFBF5` | `#17130F` | `theme.light/dark.backgroundColor` |
| `surface` | `#F6EFE6` | `#221C16` | `secondaryBackgroundColor` |
| `text` | `#2A211B` | `#F3ECE3` | `textColor` |
| `border` | `#E8DCCB` | `#3A3027` | `borderColor` |
| `accent` (Marigold) | `#D97706` | `#F59E0B` | `primaryColor` + `--bi-accent` |
| `accent` (Peacock) | `#0F766E` | `#2DD4BF` | runtime, see §5 |
| `accent` (Rani) | `#BE185D` | `#F472B6` | runtime, see §5 |
| `accent-soft` | `#FEF3C7` (per accent) | `color-mix(accent 22%, transparent)` | `--bi-accent-soft` (pill backgrounds) |
| `ok` (Local) | `#15803D` | `#4ADE80` | `--bi-ok`, `greenColor` |
| `warn` (External call) | `#B45309` | `#FBBF24` | `--bi-warn`, `orangeColor` |
| `radius` | `0.75rem` | same | `baseRadius`, `--bi-radius` |
| `font` | `sans-serif` (system) | same | `font`. A custom face via `fontFaces` must be served from `static/` to stay offline. |

`config.toml` shape (tested in the prototype):

```toml
[theme]
baseRadius = "0.75rem"
font = "sans-serif"

[theme.light]
primaryColor = "#D97706"
backgroundColor = "#FFFBF5"
secondaryBackgroundColor = "#F6EFE6"
textColor = "#2A211B"
borderColor = "#E8DCCB"

[theme.dark]
primaryColor = "#F59E0B"
backgroundColor = "#17130F"
secondaryBackgroundColor = "#221C16"
textColor = "#F3ECE3"
borderColor = "#3A3027"

[client]
toolbarMode = "minimal"
```

## 7. Recommendation

1. **Upgrade to `streamlit==1.67.0`** in COP-67. The tests pass, and every pattern the redesign
   needs except drag-and-drop is stock.
2. **Move to `st.navigation`.** Use top position on desktop. It collapses on a phone by itself. Keep
   the existing page files and wrap them in `st.Page`.
3. **Tokens in one file** (`app/components/theme.py`), mirrored into `config.toml`. Light/dark comes
   from `[theme.light]`/`[theme.dark]`. Accents use the `set_option` route with the CSS fallback noted.
4. **No drag-and-drop.** Use ordered multiselect for widgets and status selectors for the board.
5. **Phone check in CI-like fashion.** Re-run `r14_shoot.py` on each UI PR and attach the 375 px shot.

What we lose: drag-to-reorder and drag-between-columns, and per-device accents (the accent is
per-install, not per-browser).

## 8. Decision (filled in after the team vote, due Wed 25 Nov)

- **Decided:** _direction_ on _date_ by _who was present_
- **Vote:** _tally_
- **Reason:**
- **Follow-up tickets:** COP-67 (shell), COP-68 (Today), COP-69 (Events / Vendors)

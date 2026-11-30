# Bicholia theme presets (COP-70)

The colour, type and shape tokens behind [bicholia-mockups.html](bicholia-mockups.html), and where
each one goes in Streamlit 1.67. Streamlit's own options and their limits are in
[R14](../research/R14-frontend-revamp.md) (COP-66).

There are three layers, in this order:

1. **Base tokens** shared by all directions: Light and Dark.
2. **Direction overrides** (A Studio, B Atelier, C Control room): background, surfaces, radius,
   spacing and fonts. Only the winning direction ships.
3. **Accent preset**, one of 4. The user picks it in Settings.

Each token goes to one of two places:

- **`config.toml`:** Streamlit's native widgets (buttons, inputs, tabs, `st.container(border=True)`)
  read it.
- **CSS variable** (`--bi-*`): injected once with `st.html("<style>…</style>")` from
  `app/components/theme.py`, for our own cards, pills and the privacy chip.

## 1. Base tokens (direction A values)

| Token | Light | Dark | `config.toml` (`[theme.light]` / `[theme.dark]`) | CSS |
|---|---|---|---|---|
| `bg` | `#f4f5f7` | `#121418` | `backgroundColor` | `--bi-bg` |
| `surface` (cards) | `#ffffff` | `#1a1d23` | – (CSS only) | `--bi-surface` |
| `surface-2` (inputs, sidebar) | `#eef0f3` | `#23272f` | `secondaryBackgroundColor` | `--bi-surface-2` |
| `fg` | `#1b1e24` | `#e9eaee` | `textColor` | `--bi-fg` |
| `muted` | `#646a75` | `#9aa1ad` | – | `--bi-muted` |
| `line` | `#dfe2e7` | `#2e333c` | `borderColor` | `--bi-line` |
| `ok` (Local chip, Completed) | `#1f8a4c` | `#4cc27f` | `greenColor` | `--bi-ok` |
| `ok-soft` | `#e2f3e8` | `#173326` | – | `--bi-ok-soft` |
| `warn` (External call, needs reply) | `#a76100` | `#f0a640` | `orangeColor` | `--bi-warn` |
| `warn-soft` | `#fbeedb` | `#3a2a12` | – | `--bi-warn-soft` |
| `bad` (overdue) | `#c0392b` | `#ff7b6b` | `redColor` | `--bi-bad` |
| `bad-soft` | `#f9e3e0` | `#3d1c19` | – | `--bi-bad-soft` |
| `info` (Quoted) | `#2f5bd3` | `#8fb0ff` | `blueColor` | `--bi-info` |
| `info-soft` | `#e4ebfb` | `#1d2a48` | – | `--bi-info-soft` |
| `accent` | from the preset (§3) | same | `primaryColor` | `--bi-accent` |
| `accent-soft` | `color-mix(in oklab, accent 16%, surface)` | same formula | – | `--bi-accent-soft` |

## 2. Direction overrides

Only the tokens that change. Everything else comes from §1.

| Token | A · Studio | B · Atelier | C · Control room | Goes to |
|---|---|---|---|---|
| `bg` light / dark | §1 | `#f7f3f1` / `#171312` | `#eceef1` / `#0d0f12` | `backgroundColor` |
| `surface` light / dark | §1 | `#ffffff` / `#211c1a` | `#fbfbfc` / `#15181d` | `--bi-surface` |
| `surface-2` light / dark | §1 | `#f1ebe8` / `#2b2522` | `#e4e7eb` / `#1d2128` | `secondaryBackgroundColor` |
| `line` light / dark | §1 | `#e8dfdb` / `#3a322e` | `#d3d8de` / `#2a2f37` | `borderColor` |
| `muted` light / dark | §1 | `#6e6460` / `#b0a49e` | §1 | `--bi-muted` |
| `radius` / `radius-sm` | `10px` / `6px` | `20px` / `12px` | `4px` / `3px` | `baseRadius` / `buttonRadius` |
| `gap` / `pad` | `14px` / `16px` | `18px` / `20px` | `10px` / `12px` | `st.columns(gap=…)`, `--bi-pad` |
| Body font | Plus Jakarta Sans | DM Sans | IBM Plex Sans | `font` |
| Heading font | Plus Jakarta Sans | Bricolage Grotesque | IBM Plex Sans | `headingFont` |
| Number font | Plus Jakarta Sans | Bricolage Grotesque | IBM Plex Mono | `codeFont` + `--bi-f-num` |
| Navigation | sidebar | `st.navigation(position="top")` | collapsed sidebar | `app/main.py` |
| Widget columns | 3 | 2 | 4 | `st.columns(n)` |

**Fonts must work offline.** The mock-up loads them from Google Fonts. The app must ship the font
files in `static/` and declare them with `[[theme.fontFaces]]`, or fall back to `sans-serif`
(R14 §6). All the fonts above use the SIL Open Font License.

## 3. Accent presets

| Preset | `accent` | Text on accent (`accent-ink`) |
|---|---|---|
| **Marigold** (default) | `#d98a00` | `#1b1300` (dark) |
| Indigo | `#4f46e5` | `#ffffff` |
| Rose | `#d6336c` | `#ffffff` |
| Teal | `#0f8f7e` | `#ffffff` |

- The accent is the same in Light and Dark in the mock-ups. If a dark-mode check shows too little
  contrast, add a lighter dark value per preset; the token name stays the same.
- **Text on the accent:** `config.toml` has no setting for it, so Marigold's dark ink on primary
  buttons needs one CSS rule (`.stButton button[kind="primary"] { color: var(--bi-accent-ink); }`).
- **Switching at runtime:** CSS alone does not recolour native widgets. R14 §5 found that
  `st._config.set_option("theme.primaryColor", …)` works, but it is a private API and applies to
  every open browser (the accent is per install, not per device).
- R14 §6 proposed 3 provisional accents (Marigold, Peacock, Rani) before these mock-ups existed.
  The vote picks the final set; only the values change, not the token names.

## 4. Example: direction A, Marigold

```toml
# .streamlit/config.toml
[theme]
baseRadius = "10px"
buttonRadius = "6px"
font = "Plus Jakarta Sans, sans-serif"
headingFont = "Plus Jakarta Sans, sans-serif"

[theme.light]
primaryColor = "#d98a00"
backgroundColor = "#f4f5f7"
secondaryBackgroundColor = "#eef0f3"
textColor = "#1b1e24"
borderColor = "#dfe2e7"
greenColor = "#1f8a4c"
orangeColor = "#a76100"
redColor = "#c0392b"
blueColor = "#2f5bd3"

[theme.dark]
primaryColor = "#d98a00"
backgroundColor = "#121418"
secondaryBackgroundColor = "#23272f"
textColor = "#e9eaee"
borderColor = "#2e333c"
greenColor = "#4cc27f"
orangeColor = "#f0a640"
redColor = "#ff7b6b"
blueColor = "#8fb0ff"

[client]
toolbarMode = "minimal"
```

```css
/* injected by app/components/theme.py; dark values chosen with st.context.theme.type */
:root {
  --bi-surface: #ffffff;
  --bi-muted: #646a75;
  --bi-accent: #d98a00;
  --bi-accent-ink: #1b1300;
  --bi-accent-soft: color-mix(in oklab, var(--bi-accent) 16%, var(--bi-surface));
  --bi-ok-soft: #e2f3e8;
  --bi-warn-soft: #fbeedb;
  --bi-bad-soft: #f9e3e0;
  --bi-info-soft: #e4ebfb;
  --bi-pad: 16px;
}
```

COP-67 (shell and themes) builds the chosen direction from these tables.

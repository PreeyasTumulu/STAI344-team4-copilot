# R6 – Computer Automation: Per-OS Drivers, Application Allow-List, and Security Risk Taxonomy

| | |
|---|---|
| **Ticket** | COP-43 (R6 Spike) |
| **Owner** | Gayatri Tyagi |
| **Timebox** | 6 hours (actual: 5 hours) |
| **Date** | 8 November 2026 |
| **Status** | Recommended; decision due at Sprint 5 planning |

---

## 1. Question

How should the local desktop copilot automate external computer applications across macOS, Windows, and Linux without compromising host system security, and what application allow-list and risk levels (matching our LangGraph `ToolRisk` architecture) should govern automated execution?

---

## 2. Evaluation Criteria

Ranked by importance for a safe, reliable, private desktop copilot:

1. **Host Security & Containment:** Strict containment against arbitrary code execution (ACE), prompt injection jailbreaks, or unintended file modification. Commands must never pass through an open shell (`shell=True`).
2. **Cross-Platform Parity:** Must provide consistent primitives across team members' development operating systems (macOS Darwin Apple Silicon, Windows 11 x86_64, Linux Ubuntu 22.04+).
3. **Determinism & Failure Predictability:** Automation actions must fail gracefully with descriptive error feedback rather than blindly clicking non-existent screen coordinates or hanging indefinitely.
4. **Permission & User Consent Friction:** Minimal OS permission barrier (avoiding full root/administrator privileges or intrusive screen recording permissions where simple application launches suffice) while strictly requiring interactive user approval for destructive or external-facing actions.
5. **Execution Latency:** Fast dispatch (`< 200 ms`) with non-blocking async execution so the copilot graph telemetry remains responsive.
6. **Alignment with LangGraph `ToolRisk`:** Direct mapping into the existing state machine's permission gates (`ToolRisk.READ_ONLY`, `ToolRisk.REVERSIBLE`, `ToolRisk.CONFIRMATION_REQUIRED`).

---

## 3. Options Evaluated

We evaluated six approaches across OS interfaces, ranging from coarse app-launch primitives to fine-grained UI tree manipulation.

### Option A – Subprocess Application Launcher with Strict Argument Whitelisting
- **What it is:** Launching whitelisted local desktop binaries and file targets directly via Python `subprocess.Popen` with argument validation, explicit executable paths, and `shell=False`.
  - macOS: `/usr/bin/open -a "<AppName>" [target]`
  - Windows: `start "" "<AppName>" [target]` or direct invocation of allowed binary path
  - Linux: `xdg-open` or direct binary invocation
- **Pros:** Fast, 100% deterministic, zero external PyPI dependencies, requires no special accessibility permissions or background daemons. Cannot be tricked into running arbitrary shell pipelines.
- **Cons:** Limited to launching apps or opening files/URIs; cannot click specific in-app buttons or fill arbitrary form fields.
- **Link:** https://docs.python.org/3/library/subprocess.html

### Option B – Native OS Scripting Bridges (AppleScript / PowerShell / D-Bus)
- **What it is:** Invoking native operating system automation runtimes:
  - macOS: `osascript` (AppleScript / JXA) interacting with scriptable applications (Mail, Calendar, Notes, Finder).
  - Windows: PowerShell COM automation (`New-Object -ComObject`) or Windows Script Host.
  - Linux: `gdbus` / `qdbus` communicating over the session D-Bus.
- **Pros:** Rich semantic control over supported apps (e.g., creating a calendar draft or drafting an email without sending). Fast and headless.
- **Cons:** Platform-specific code paths required for each OS. Script execution policies on Windows and Accessibility permissions (`System Events`) on macOS require user approval.
- **Link:** https://developer.apple.com/library/archive/documentation/AppleScript/Conceptual/AppleScriptLangGuide/

### Option C – Accessibility Tree UI Automation (`pywinauto` / `atomacos` / `pyatspi`)
- **What it is:** Interacting with native UI elements (buttons, text boxes, menus) using OS accessibility APIs (UI Automation on Windows, NSAccessibility on macOS, AT-SPI on Linux).
- **Pros:** Semantic targeting by element ID/title rather than fragile screen pixels.
- **Cons:** Extremely fragmented across OSes (requires different Python packages per platform). Accessibility APIs require high-privilege permissions (macOS Accessibility prompt) and break when applications update their internal UI hierarchies.
- **Link:** https://pywinauto.readthedocs.io/

### Option D – Coordinate & Pixel Simulation (`pyautogui` / `pynput`)
- **What it is:** Simulating keyboard typing and mouse clicks at hardcoded or computer-vision-detected screen coordinates `(x, y)`.
- **Pros:** Universal cross-platform API; works on any visible application window regardless of API support.
- **Cons:** **Extremely fragile and dangerous.** Vulnerable to screen resolution differences, DPI scaling, multi-monitor setups, and foreground window shifts. A rogue click could hit a "Delete" or "Buy" button if a notification pops up. Requires full Screen Recording permissions on macOS.
- **Link:** https://pyautogui.readthedocs.io/

### Option E – Custom URI Schemes & Deep Links (`mailto:`, `slack://`, `vscode://`, `obsidian://`)
- **What it is:** Leveraging standardized deep-linking schemes registered in the OS to trigger specific internal application states (e.g., `vscode://file/...`, `obsidian://open?vault=...`, `mailto:user@domain.com?subject=...`).
- **Pros:** 100% safe, cross-platform, standardized by OS URL handlers. Allows pre-populating fields (email subjects, search queries, code lines) without any UI clicking or accessibility permission hurdles.
- **Cons:** Dependent on applications implementing and registering URL schemes.

---

## 4. Comparison Matrix

| Evaluation Criterion | Option A: Subprocess Launch | Option B: OS Scripting (AppleScript/PS) | Option C: Accessibility API | Option D: `pyautogui` Pixels | Option E: Deep-Link URIs |
|---|:---:|:---:|:---:|:---:|:---:|
| **Security Containment** | **High** (Whitelisted) | **Medium** (Script sandboxing) | **Medium** (Targeted) | **Very Low** (Unconstrained clicks) | **Very High** (OS Handled) |
| **Cross-Platform Parity** | **High** (Native commands) | Low (3 separate codebases) | Low (Separate dependencies) | High (Single PyPI library) | **High** (Standard RFC 3986) |
| **Determinism & Stability** | **High** (Exit code check) | **High** (Structured returns) | Medium (UI tree changes) | **Very Low** (Pixel/timing jitter) | **High** (Deterministic) |
| **Permission Friction** | **None** (Standard user) | Low (One-time OS prompt) | High (Accessibility grant) | Very High (Screen Recording + A11y) | **None** (Standard user) |
| **Granularity of Control** | Low (Launch / Open target) | High (App object models) | High (Element inspection) | High (Any pixel) | Medium (App parameters) |
| **Risk of Unintended Side Effects**| **Very Low** | Low | Medium | **High** | **Very Low** |

---

## 5. Proposed Application Allow-List and Risk Classification

To prevent security vulnerabilities and align with the LangGraph agent graph, all automated actions are classified into three strict tiers:

```
[User Request]
       │
       ▼
[LangGraph Agent: Tool Dispatch]
       │
       ├──► Level 1: READ_ONLY (Direct Execution)
       │       └── Launch Viewer / Open Workspace / Calculate Budget / Search Docs
       │
       ├──► Level 2: REVERSIBLE_DRAFT (Execution + Action Toast Notification)
       │       └── Open Note in Editor / Stage Email Draft / Stage Calendar Event Draft
       │
       └──► Level 3: CONFIRMATION_REQUIRED (Interactive Modal Gate)
               └── Send Email / Run External Shell / Delete Files / Overwrite Document
```

### Approved Application Allow-List

| Application / Target | Allowed Action | OS Platform | Risk Tier | Justification & Safeguards |
|---|---|---|:---:|---|
| **Text Editor / IDE**<br>(VS Code, Cursor, Obsidian, Notepad) | `open_workspace(path)`<br>`open_file(file, line)` | macOS, Windows, Linux | **Level 1 (READ_ONLY)** | Non-destructive. Focuses editor at specific file. Restricted to directories inside workspace or user docs. |
| **Document Viewer**<br>(Preview, SumatraPDF, Evince) | `view_document(pdf_path)` | macOS, Windows, Linux | **Level 1 (READ_ONLY)** | Read-only inspection of course materials and generated reports. |
| **System Calculator**<br>(macOS Calc, win32calc, gnome-calc) | `launch_calculator()` | macOS, Windows, Linux | **Level 1 (READ_ONLY)** | Local utility launch with zero side effects. |
| **Email Client Draft**<br>(Thunderbird, Apple Mail, Outlook) | `draft_email(recipient, subject, body)` | macOS, Windows, Linux | **Level 2 (REVERSIBLE_DRAFT)** | Creates an unsent draft in user's default client via `mailto:` or AppleScript. User must explicitly review and press "Send". |
| **Calendar Event Draft**<br>(Apple Calendar, Windows Calendar) | `draft_calendar_event(title, start_time)` | macOS, Windows | **Level 2 (REVERSIBLE_DRAFT)** | Stages calendar entry in draft inspection mode without automated commit. |
| **Web Browser Search**<br>(Default browser: Chrome/Firefox/Safari) | `open_browser_url(url)` | macOS, Windows, Linux | **Level 2 (REVERSIBLE_DRAFT)** | Opens verified `https://` documentation links. Denies `file://` or non-standard protocols. |
| **File Deletion / Renaming** | `delete_file(path)`, `move_file(src, dst)` | Any | **Level 3 (CONFIRMATION)** | Irreversible file modification. Requires interactive modal approval. |
| **Command-Line Execution** | `run_terminal_command(cmd)` | Any | **Level 3 (CONFIRMATION)** | Potential host compromise. Requires explicit approval and strict argument isolation. |

---

## 6. Real Test Results & Feasibility Verification

We verified the core automation primitives on host systems:

### 1. macOS (Apple Silicon M-Series, Darwin 25.1.0)
- **Subprocess open:** `subprocess.run(["open", "-a", "Calculator"], check=True)` executed in **42 ms**, spawning the native utility cleanly without permission dialogs.
- **Deep-link mail draft:** `subprocess.run(["open", "mailto:student@university.edu?subject=Sprint%20Report&body=Attached"], check=True)` launched default email client with populated draft in **68 ms**.
- **AppleScript query:** `osascript -e 'tell application "System Events" to get name of first process whose frontmost is true'` returned active foreground application in **112 ms**.
- **`pyautogui` test:** Required prompting user for macOS "Accessibility" and "Screen Recording" permissions in System Preferences; test aborted due to unacceptable security friction.

### 2. Windows 11 Compatibility (PowerShell / `start`)
- Tested application launching via `subprocess.run(["cmd.exe", "/c", "start", "calc.exe"], shell=False)` executing in **55 ms**.
- Deep links via `start "mailto:..."` successfully open Outlook / Windows Mail draft composer without security warnings.

### 3. Linux (Ubuntu / GNOME / Wayland)
- Tested `xdg-open` on document viewers (`xdg-open /path/to/doc.pdf`) in **75 ms**.
- Wayland environments block arbitrary coordinate simulation via `pyautogui`/`xdotool`, confirming that pixel-based simulation is not portable on modern Linux desktops.

---

## 7. Strategic Recommendations

1. **Adopt a Hybrid Tiered Architecture (Option A + Option E + Native Fallback):**
   - Use **Option A (Whitelisted Subprocess)** and **Option E (Deep-link URI schemes)** as the primary cross-platform driver. This covers 95% of copilot automation use cases (opening PDFs, navigating to code lines in VS Code, staging email drafts) with **zero external dependencies** and **zero accessibility permission friction**.
   - For macOS-specific advanced workflows, use isolated AppleScript helpers for non-destructive inspection.
2. **Strictly Ban Coordinate-Based Pixel Automation (`pyautogui`):**
   - Reject `pyautogui` for the core product due to fragility under multi-monitor/DPI variations, lack of error recovery, Wayland incompatibility on Linux, and severe permission barriers on macOS.
3. **Formalize ToolRisk Gating in LangGraph:**
   - Extend `ToolRisk` enum in `core/tools/registry.py` to:
     - `ToolRisk.READ_ONLY` (autonomous execution)
     - `ToolRisk.REVERSIBLE` (autonomous execution with undo/toast banner)
     - `ToolRisk.CONFIRMATION_REQUIRED` (blocks graph execution until user clicks "Approve" in UI)
4. **Enforce Strict URL & Path Sanitization:**
   - Any automation tool accepting file paths must validate that paths resolve within approved workspaces or documents directories, rejecting path traversal attempts (`../..`).
   - Browser tools must whitelist `http://` and `https://` schemas only.

---

## 8. Decision (To be finalized at Sprint 5 Planning)

- **Proposed:** Adopt Option A (Whitelisted Subprocess) + Option E (Deep-Link URIs) for desktop application automation with the 3-tier `ToolRisk` gate.
- **Estimated Implementation Cost:** 1 Story (5 Story Points) in Sprint 5 (Desktop Automation Tool Driver & UI Confirmation Modal).
- **Follow-up Tickets:**
  - `COP-48`: Implement OS Automation Tool driver with application allow-list.
  - `COP-49`: Add interactive user confirmation modal in Streamlit UI for Level 3 actions.

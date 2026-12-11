# Antigravity Pet

A lightweight, transparent, always-on-top Windows desktop companion for **Google Antigravity** (featuring **Antigravity Pet** the baby elephant and support for custom PNG/SVG pets).

It floats near your IDE, tracks your cursor across 16 directions with natural blinking, and reacts live to Antigravity's agent lifecycle hooks.

---

## Quick Start (Windows)

1. **Clone the repository** (requires Python 3.11+):
   ```powershell
   git clone https://github.com/Hasit-16/Antigravity-Pet.git
   cd Antigravity-Pet
   ```
2. **Double-click `setup.bat`** in the folder.
   - Installs Python dependencies (`pillow`, `numpy`, `opencv-python`).
   - Connects Antigravity lifecycle hooks globally (`~/.gemini/config/hooks.json`).
   - Creates a **Start Menu** shortcut (`Antigravity Pet`) with the pet's icon.
   - Launches the pet immediately.
3. **Launch anytime from Windows Search**:
   Press the **Windows** key, type **`Antigravity Pet`**, and click it.

> Standalone `.exe` downloads on GitHub Releases are planned for a future release.

---

## Supported Antigravity Surfaces

Global hooks in `~/.gemini/config/hooks.json` monitor **all workspaces** across:
- **Antigravity 2.0 App** (`~/.gemini/antigravity`)
- **Antigravity IDE** (`~/.gemini/antigravity-ide` — Agent / Sidebar Chat mode)
- **Antigravity CLI (`agy`)** (`~/.gemini/antigravity-cli`)

> Note: Passive inline Tab/Supercomplete suggestions in Antigravity IDE do not run the agent loop and do not emit lifecycle hooks.

---

## Features & Controls

- **Antigravity Pet Manager** (`Right-click → Pet Manager...` or `http://127.0.0.1:47821/ui`):
  - Switch pets or upload custom **PNG / SVG** sprite sheets with editable grid layouts and millisecond frame timings.
  - Resize smoothly (`64–288 px`) via slider, editable pixel box, right-click **Size** menu, or **`Ctrl + MouseWheel`** on the pet.
  - Configure **Eye Tracking** (`Center Deadzone`, `Follow Distance`), **Visibility Mode** (`Always on screen` vs `Only when Antigravity is active`), **Double-Click Action** (`Wave` / `Jump`), **Hover Status Pill**, **Notification Chimes**, and **Start with Windows**.
- **Dark Right-Click Menu** (on the pet or system tray icon):
  - Live `{Pet Name} · {Status}` header, **Test animations**, **Size**, **Snap near Corner**, quick toggles, **Hide/Show Pet**, and **Quit**.
- **Drag-to-Move**: Left-click and drag anywhere (`run_right` / `run_left` play dynamically; position is saved).

---

## Verified Event & Interaction Mapping

| Reaction | Row / Frames | Durations (ms) | Trigger (Live Hook or Local Interaction) | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Idle & Blink** | Row `0` (`6`) | `280, 110, 110, 140, 140, 320` | Startup, `SessionStart`, `Stop(USER_CANCELED)`, post-`review` (`6s`) / post-`failed` (`8s`) timeout, cursor near center, far away, or still for `20s` | Default resting state; honors full `320ms` final delay |
| **16-Dir Eye Tracking** | Rows `9–10` (`16`) | Held per direction (`300ms` blink every `3.2s`) | Cursor around pet (`54px .. 320px` from center) while `idle` | Holds closest `22.5°` clockwise pose with same-direction blinks; returns to `idle` after `20s` of no cursor movement (resets when moved) |
| **Working (Focused)** | Row `7` (`6`) | `120, 120, 120, 120, 120, 220` | `PreInvocation`, `PreToolUse` (non-input tools), `PostInvocation`, `PostToolUse` (no `error`) | Loops while agent is active |
| **Waiting (Expectant)** | Row `6` (`6`) | `150, 150, 150, 150, 150, 260` | `PreToolUse` with `toolCall.name == "ask_question"` | Clears on `PostToolUse(ask_question)` or `Stop`; tool approval prompts are an event gap |
| **Recoverable Tool Error** | Row `5` (`8`, brief) → Row `7` | `140×7, 240` | `PostToolUse` with non-empty `error` | Brief `1.2s` droop that snaps back to `working` on next `PreInvocation`/`PreToolUse` or timeout |
| **Task Failed (Terminal)** | Row `5` (`8`, sustained) | `140×7, 240` | `Stop` with non-empty `error` or `terminationReason` in `ERROR`, `MAX_*`, `TERMINAL_CUSTOM_HOOK` | Holds `8s` (or until clicked / next prompt) |
| **Review (Curious)** | Row `8` (`6`) | `150, 150, 150, 150, 150, 280` | `Stop` with empty `error` and `NO_TOOL_CALL` / `INJECTED_RESPONSE` / `TERMINAL_STEP_TYPE` | Holds `6s` (or until clicked / next prompt) |
| **Run Right / Run Left** | Row `1` (`8`) / Row `2` (`8`) | `120×7, 220` | Left-click + drag pet right or left | Also in **Test animations** |
| **Wave / Jump** | Row `3` (`4`) / Row `4` (`5`) | `140×3, 280` / `140×4, 280` | Double-click or **Test animations** menu | Wave plays `4` cycles; Jump plays `2` cycles |

---

## Uninstall

Double-click **`uninstall.bat`** in the repo folder to close the running pet, remove the **Antigravity Pet** Start Menu shortcut, and remove the `antigravity-pet` entry from `~/.gemini/config/hooks.json`.

---

## Development & Tests

Run the unit and integration test suite:
```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

Simulate Antigravity hook sequences against a running pet:
```powershell
python scripts\test_events.py normal
python scripts\test_events.py waiting
python scripts\test_events.py recoverable_error
python scripts\test_events.py task_failed
```

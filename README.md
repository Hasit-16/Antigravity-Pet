# Clover — Antigravity Windows Desktop Pet (V2)

Clover is a lightweight, transparent, always-on-top Windows desktop companion that floats near Google Antigravity and reacts to live agent lifecycle hooks, with a standalone dark Pet Manager for custom PNG/SVG pets, live resizing, and behavior tuning.

## Quick Start

1. **Launch Clover** on your interactive Windows desktop:
   - Double-click `launch_clover.pyw` in File Explorer, **or**
   - Press `Win + R` (or open PowerShell) and run:
     ```powershell
     pythonw "d:\Projects\Antigravity Pet\launch_clover.pyw"
     ```
2. **Verify Clover is running & receiving events**:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:47821/health
   ```
   You should also see Clover's elephant icon in the Windows system tray.

## Supported Antigravity Surfaces

Global hooks in `~/.gemini/config/hooks.json` monitor **all workspaces** across:
- **Antigravity 2.0 App** (`~/.gemini/antigravity`)
- **Antigravity IDE** (`~/.gemini/antigravity-ide` — Agent / Sidebar Chat mode)
- **Antigravity CLI (`agy`)** (`~/.gemini/antigravity-cli`)

> Note: Passive inline Tab/Supercomplete suggestions in Antigravity IDE do not run the agent loop and do not emit lifecycle hooks.

## Verified Event & Interaction Mapping

| Clover Reaction | Row / Frames | Durations (ms) | Trigger (Live Hook or Local Interaction) | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Idle & Blink** | Row `0` (`6`) | `280, 110, 110, 140, 140, 320` | Startup, `SessionStart`, `Stop(USER_CANCELED)`, post-`review` (`6s`) / post-`failed` (`8s`) timeout, cursor near center (`<= 42px`), or cursor far away (`>= 360px`) | Default resting state; honors full `320ms` final delay |
| **16-Dir Mouse Look** | Rows `9–10` (`16`) | Held per direction | Cursor around Clover (`54px .. 320px` from center) while `idle` | Holds closest `22.5°` clockwise pose until cursor moves to another sector or leaves the range |
| **Working (Focused)** | Row `7` (`6`) | `120, 120, 120, 120, 120, 220` | `PreInvocation`, `PreToolUse` (non-input tools), `PostInvocation`, `PostToolUse` (no `error`) | Loops while agent is active |
| **Waiting (Expectant)** | Row `6` (`6`) | `150, 150, 150, 150, 150, 260` | `PreToolUse` with `toolCall.name == "ask_question"` | Clears on `PostToolUse(ask_question)` or `Stop`; permission prompts are an event gap |
| **Recoverable Tool Error** | Row `5` (`8`, brief) -> Row `7` | `140×7, 240` | `PostToolUse` with non-empty `error` | Brief `1.2s` droop that snaps back to `working` on next `PreInvocation`/`PreToolUse` or timeout |
| **Task Failed (Terminal)** | Row `5` (`8`, sustained) | `140×7, 240` | `Stop` with non-empty `error` or `terminationReason` in `ERROR`, `MAX_*`, `TERMINAL_CUSTOM_HOOK` | Holds `8s` (or until clicked / next prompt) |
| **Review (Curious)** | Row `8` (`6`) | `150, 150, 150, 150, 150, 280` | `Stop` with empty `error` and `NO_TOOL_CALL` / `INJECTED_RESPONSE` / `TERMINAL_STEP_TYPE` | Holds `6s` (or until clicked / next prompt) |
| **Run Right / Run Left** | Row `1` (`8`) / Row `2` (`8`) | `120×7, 220` | Left-click + drag Clover right or left | Also in **Test animations** |
| **Wave / Jump** | Row `3` (`4`) / Row `4` (`5`) | `140×3, 280` / `140×4, 280` | **Test animations** menu (manual in V1) | Plays 2 cycles then returns to live state |

## How to Test Everything

### 1. Interactive Desktop, Pet Manager & Menu Checks
Right-click Clover (or its tray icon):
- **Pet Manager...**: Opens `http://127.0.0.1:47821/ui` to switch or upload custom PNG/SVG pets, tune frame timings and Eye Tracking sliders, toggle `Only when Antigravity active`, hover status pills, chimes, and Windows auto-start.
- **Test animations**: Preview `Idle & Blink`, `Working`, `Waiting`, `Review`, `Failed`, `Run Right`, `Run Left`, `Wave`, `Jump`, `Look 16-Dir Sweep`, and `Resume Live Mode`.
- **Size** (or `Ctrl + MouseWheel` on pet): Resize smoothly between `64 px` and `288 px`.
- **Double-click** pet to trigger `Wave` / `Jump`.
- **Snap near Corner**, **Only when Antigravity active**, **Always on top**, **Notification chimes**, **Hide/Show Pet**, and **Quit**.

### 2. Synthetic Hook Scenarios
With Clover running, simulate full lifecycle sequences from PowerShell:
```powershell
python "d:\Projects\Antigravity Pet\scripts\test_events.py" normal
python "d:\Projects\Antigravity Pet\scripts\test_events.py" waiting
python "d:\Projects\Antigravity Pet\scripts\test_events.py" recoverable_error
python "d:\Projects\Antigravity Pet\scripts\test_events.py" task_failed
```

### 3. Automated Unit & Relay Tests
```powershell
$env:PYTHONPATH = "d:\Projects\Antigravity Pet\src"
python -m unittest discover -s "d:\Projects\Antigravity Pet\tests" -v
```

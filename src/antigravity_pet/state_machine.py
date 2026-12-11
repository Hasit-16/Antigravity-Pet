"""Antigravity Pet state machine: Antigravity hook tracking, error recovery, and 16-dir look."""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass

from .sprites import ANIMATION_SPECS, LOOK_DIRECTIONS, AnimationSpec, resolve_frame_index

TERMINAL_ERROR_REASONS = frozenset(
    {
        "ERROR",
        "MAX_INVOCATIONS",
        "MAX_FORCED_INVOCATIONS",
        "MAX_TOKEN_BUDGET_EXCEEDED",
        "TERMINAL_CUSTOM_HOOK",
    }
)

REVIEW_REASONS = frozenset(
    {
        "NO_TOOL_CALL",
        "INJECTED_RESPONSE",
        "TERMINAL_STEP_TYPE",
    }
)

STATE_PRIORITY = {
    "idle": 0,
    "review": 1,
    "task_failed": 2,
    "tool_flinch": 3,
    "working": 4,
    "waiting": 5,
}

STATE_TO_ANIMATION = {
    "idle": "idle",
    "working": "working",
    "waiting": "waiting",
    "tool_flinch": "failed",
    "task_failed": "failed",
    "review": "review",
}

TOOL_FLINCH_SECONDS = 1.2
REVIEW_HOLD_SECONDS = 6.0
TASK_FAILED_HOLD_SECONDS = 8.0
SESSION_STALE_SECONDS = 600.0
LOOK_SWEEP_FPS = 8.0
LOOK_BLINK_PERIOD_MS = 3200.0
LOOK_BLINK_DURATION_MS = 300.0
LOOK_INACTIVITY_TIMEOUT_S = 20.0
CURSOR_MOVE_DEADBAND_PX = 1.5


def compute_look_sector(dx: float, dy: float) -> int:
    """Return nearest clockwise 22.5-degree sector in [0, 15], where 0 is straight up."""
    angle_deg = (math.degrees(math.atan2(dx, -dy)) + 360.0) % 360.0
    return int((angle_deg + 11.25) // 22.5) % LOOK_DIRECTIONS


@dataclass
class SessionStatus:
    """Tracked lifecycle state for a single Antigravity conversation."""

    conversation_id: str
    state: str = "idle"
    updated_at: float = 0.0
    expires_at: float | None = None
    last_error: str = ""
    active_tool: str = ""


@dataclass(frozen=True)
class RenderDecision:
    """Resolved animation/pose and frame index for the current tick."""

    animation_name: str
    frame_index: int
    mode_label: str


class PetStateMachine:
    """Thread-safe state reducer for Antigravity hooks, mouse look, dragging, and previews."""

    def __init__(
        self,
        close_enter_px: float = 42.0,
        close_exit_px: float = 54.0,
        far_enter_px: float = 320.0,
        far_exit_px: float = 360.0,
        look_timeout_s: float = LOOK_INACTIVITY_TIMEOUT_S,
    ) -> None:
        self._lock = threading.Lock()
        self._close_enter_px = close_enter_px
        self._close_exit_px = close_exit_px
        self._far_enter_px = far_enter_px
        self._far_exit_px = far_exit_px
        self._look_timeout_s = max(0.0, float(look_timeout_s))
        self._sessions: dict[str, SessionStatus] = {}
        self._looking_active = False
        self._look_started_at: float | None = None
        self._look_last_activity_at: float | None = None
        self._last_cursor_pos: tuple[float, float] | None = None
        self._look_timed_out = False
        self._dragging = False
        self._drag_anim = "run_right"
        self._manual_mode: str | None = None
        self._manual_started_at: float = 0.0
        self._active_anim = "idle"
        self._anim_started_at = time.monotonic()
        self._specs: dict[str, AnimationSpec] = dict(ANIMATION_SPECS)
        self._last_chime_agg_state = "idle"
        self._pending_chime: str | None = None

    def set_animation_specs(self, specs: dict[str, AnimationSpec]) -> None:
        """Update active animation frame timings (for custom pets or live overrides)."""
        with self._lock:
            self._specs = dict(specs)

    def consume_chime_event(self) -> str | None:
        """Return and clear any pending state-transition chime (`review`, `waiting`, `task_failed`)."""
        with self._lock:
            chime = self._pending_chime
            self._pending_chime = None
            return chime

    def status_label(self, now: float | None = None) -> str:
        """Return a concise status pill label describing the pet's current state."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            self._prune_and_expire_locked(ts)
            if self._dragging:
                return "Moving..."
            if self._manual_mode:
                return f"Preview: {self._manual_mode}"
            if not self._sessions:
                return "Idle"
            best = max(self._sessions.values(), key=lambda s: (STATE_PRIORITY[s.state], s.updated_at))
            if best.state == "waiting":
                return "Waiting for input"
            if best.state == "working":
                if best.active_tool:
                    return f"Working ({best.active_tool})"
                return "Working..."
            if best.state == "tool_flinch":
                return "Tool hiccup — retrying"
            if best.state == "task_failed":
                return "Task failed"
            if best.state == "review":
                return "Ready for review"
            return "Idle"

    def set_look_radii(
        self,
        close_enter_px: float,
        close_exit_px: float,
        far_enter_px: float,
        far_exit_px: float,
    ) -> None:
        """Update inner and outer cursor-tracking radii when pet display size changes."""
        with self._lock:
            self._close_enter_px = close_enter_px
            self._close_exit_px = close_exit_px
            self._far_enter_px = far_enter_px
            self._far_exit_px = far_exit_px

    def handle_hook_event(self, payload: dict, now: float | None = None) -> str:
        """Consume a normalized Antigravity hook event and return the new aggregated state."""
        ts = time.monotonic() if now is None else now
        event = str(payload.get("hookEventName") or payload.get("event") or "")
        conv_id = str(payload.get("conversationId") or "default")
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name") or payload.get("toolName") or "")
        error = str(payload.get("error") or "").strip()
        termination_reason = str(payload.get("terminationReason") or "").strip()

        with self._lock:
            # Live agent activity exits persistent manual previews so Antigravity Pet stays accurate.
            if self._manual_mode is not None:
                self._manual_mode = None

            session = self._sessions.get(conv_id)
            if session is None:
                session = SessionStatus(conversation_id=conv_id, updated_at=ts)
                self._sessions[conv_id] = session

            session.updated_at = ts

            if event == "SessionStart":
                session.state = "idle"
                session.expires_at = None
                session.last_error = ""
                session.active_tool = ""
            elif event == "PreInvocation":
                session.state = "working"
                session.expires_at = None
                session.active_tool = ""
            elif event == "PostInvocation":
                session.state = "working"
                session.expires_at = None
            elif event == "PreToolUse":
                session.active_tool = tool_name
                if tool_name == "ask_question":
                    session.state = "waiting"
                else:
                    session.state = "working"
                session.expires_at = None
            elif event == "PostToolUse":
                session.active_tool = ""
                if error:
                    session.state = "tool_flinch"
                    session.last_error = error
                    session.expires_at = ts + TOOL_FLINCH_SECONDS
                else:
                    session.state = "working"
                    session.expires_at = None
            elif event == "Stop":
                session.active_tool = ""
                if error or termination_reason in TERMINAL_ERROR_REASONS:
                    session.state = "task_failed"
                    session.last_error = error or termination_reason
                    session.expires_at = ts + TASK_FAILED_HOLD_SECONDS
                elif termination_reason == "USER_CANCELED":
                    session.state = "idle"
                    session.expires_at = None
                    session.last_error = ""
                elif termination_reason in REVIEW_REASONS or not termination_reason:
                    session.state = "review"
                    session.expires_at = ts + REVIEW_HOLD_SECONDS
                    session.last_error = ""
                else:
                    session.state = "review"
                    session.expires_at = ts + REVIEW_HOLD_SECONDS

            self._prune_and_expire_locked(ts)
            agg = self._aggregate_state_locked()
            if agg != self._last_chime_agg_state:
                if agg in ("waiting", "review", "task_failed"):
                    self._pending_chime = agg
                self._last_chime_agg_state = agg
            return agg

    def trigger_preview(self, mode: str, now: float | None = None) -> None:
        """Activate a manual animation preview from the menu, or `'auto'` to resume live mode."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            if mode == "auto":
                self._manual_mode = None
            else:
                self._manual_mode = mode
                self._manual_started_at = ts
                self._active_anim = mode
                self._anim_started_at = ts
                self._look_started_at = None

    def dismiss_transient(self, now: float | None = None) -> None:
        """Return review or failed states back to idle on user click."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            if self._manual_mode is not None:
                self._manual_mode = None
            for session in self._sessions.values():
                if session.state in {"review", "task_failed", "tool_flinch"}:
                    session.state = "idle"
                    session.expires_at = None
                    session.updated_at = ts

    def set_dragging(self, active: bool, dx: float = 0.0, now: float | None = None) -> None:
        """Update dragging state and horizontal run direction."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            if active and not self._dragging:
                self._manual_mode = None
                self._anim_started_at = ts
                self._look_started_at = None
            self._dragging = active
            if active:
                if dx > 1.0:
                    self._drag_anim = "run_right"
                elif dx < -1.0:
                    self._drag_anim = "run_left"

    def step(
        self,
        dx_to_cursor: float,
        dy_to_cursor: float,
        now: float | None = None,
    ) -> RenderDecision:
        """Advance timers and resolve which animation and frame index should render now."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            self._prune_and_expire_locked(ts)

            if self._dragging:
                anim_name = self._drag_anim
                return self._resolve_frame_locked(anim_name, ts, mode_label=f"dragging:{anim_name}")

            cursor_moved = self._update_cursor_moved_locked(dx_to_cursor, dy_to_cursor)

            if self._manual_mode is not None:
                return self._resolve_manual_locked(dx_to_cursor, dy_to_cursor, ts)

            return self._resolve_auto_locked(dx_to_cursor, dy_to_cursor, ts, cursor_moved)

    def _update_cursor_moved_locked(self, dx: float, dy: float) -> bool:
        if self._last_cursor_pos is None:
            self._last_cursor_pos = (dx, dy)
            return False
        lx, ly = self._last_cursor_pos
        if math.hypot(dx - lx, dy - ly) > CURSOR_MOVE_DEADBAND_PX:
            self._last_cursor_pos = (dx, dy)
            self._look_timed_out = False
            return True
        return False

    def _resolve_auto_locked(
        self,
        dx_to_cursor: float,
        dy_to_cursor: float,
        ts: float,
        cursor_moved: bool = False,
    ) -> RenderDecision:
        agg_state = self._aggregate_state_locked()
        if agg_state == "idle":
            dist = math.hypot(dx_to_cursor, dy_to_cursor)

            if self._looking_active:
                if cursor_moved or self._look_last_activity_at is None:
                    self._look_last_activity_at = ts
                inactive_s = ts - self._look_last_activity_at
                if dist <= self._close_enter_px or dist >= self._far_exit_px:
                    self._looking_active = False
                    self._look_started_at = None
                    self._look_last_activity_at = None
                    self._look_timed_out = False
                elif self._look_timeout_s > 0.0 and inactive_s >= self._look_timeout_s:
                    self._looking_active = False
                    self._look_started_at = None
                    self._look_last_activity_at = None
                    self._look_timed_out = True
            else:
                if dist <= self._close_enter_px or dist >= self._far_exit_px:
                    self._look_timed_out = False
                elif not self._look_timed_out and self._close_exit_px <= dist <= self._far_enter_px:
                    self._looking_active = True
                    self._look_started_at = ts
                    self._look_last_activity_at = ts

            if self._looking_active:
                if self._look_started_at is None:
                    self._look_started_at = ts
                sector = compute_look_sector(dx_to_cursor, dy_to_cursor)
                elapsed_ms = max(0.0, (ts - self._look_started_at) * 1000.0)
                phase_ms = elapsed_ms % LOOK_BLINK_PERIOD_MS
                is_blinking = phase_ms >= (LOOK_BLINK_PERIOD_MS - LOOK_BLINK_DURATION_MS)
                anim_name = f"look_blink_{sector}" if is_blinking else f"look_{sector}"
                self._sync_anim_clock_locked(anim_name, ts)
                return RenderDecision(anim_name, 0, f"idle:{anim_name}")

            return self._resolve_frame_locked("idle", ts, mode_label="idle")

        self._looking_active = False
        self._look_started_at = None
        self._look_last_activity_at = None
        self._look_timed_out = False
        anim_name = STATE_TO_ANIMATION[agg_state]
        return self._resolve_frame_locked(anim_name, ts, mode_label=agg_state)

    def current_status(self, now: float | None = None) -> dict[str, object]:
        """Return a JSON-serializable snapshot of state machine status for diagnostics."""
        ts = time.monotonic() if now is None else now
        with self._lock:
            self._prune_and_expire_locked(ts)
            return {
                "aggregatedState": self._aggregate_state_locked(),
                "manualMode": self._manual_mode,
                "dragging": self._dragging,
                "sessionCount": len(self._sessions),
                "sessions": {
                    cid: {
                        "state": s.state,
                        "activeTool": s.active_tool,
                        "lastError": s.last_error,
                    }
                    for cid, s in self._sessions.items()
                },
            }

    def _prune_and_expire_locked(self, ts: float) -> None:
        stale_ids: list[str] = []
        for cid, session in self._sessions.items():
            if session.expires_at is not None and ts >= session.expires_at:
                if session.state == "tool_flinch":
                    session.state = "working"
                else:
                    session.state = "idle"
                session.expires_at = None
                session.updated_at = ts

            if session.state == "idle" and (ts - session.updated_at) > SESSION_STALE_SECONDS:
                stale_ids.append(cid)

        for cid in stale_ids:
            del self._sessions[cid]

    def _aggregate_state_locked(self) -> str:
        if not self._sessions:
            return "idle"
        best = max(self._sessions.values(), key=lambda s: (STATE_PRIORITY[s.state], s.updated_at))
        return best.state

    def _sync_anim_clock_locked(self, anim_name: str, ts: float) -> None:
        if self._active_anim != anim_name:
            self._active_anim = anim_name
            self._anim_started_at = ts

    def _resolve_frame_locked(self, anim_name: str, ts: float, mode_label: str) -> RenderDecision:
        self._sync_anim_clock_locked(anim_name, ts)
        spec = self._specs[anim_name]
        elapsed = max(0.0, ts - self._anim_started_at)
        frame_idx = resolve_frame_index(spec, elapsed)
        return RenderDecision(anim_name, frame_idx, mode_label)

    def _resolve_manual_locked(
        self,
        dx_to_cursor: float,
        dy_to_cursor: float,
        ts: float,
    ) -> RenderDecision:
        mode = self._manual_mode
        assert mode is not None
        if mode == "look_sweep":
            elapsed = max(0.0, ts - self._manual_started_at)
            step_idx = int(elapsed * LOOK_SWEEP_FPS)
            if step_idx >= LOOK_DIRECTIONS:
                self._manual_mode = None
                return self._resolve_auto_locked(dx_to_cursor, dy_to_cursor, ts)
            return RenderDecision(f"look_{step_idx}", 0, f"preview:look_sweep:{step_idx}")

        spec = self._specs.get(mode)
        if spec is None:
            self._manual_mode = None
            return self._resolve_auto_locked(dx_to_cursor, dy_to_cursor, ts)

        elapsed = max(0.0, ts - self._manual_started_at)
        if not spec.loop:
            # Play wave for 4 full cycles and other one-shot actions (jump) for 2 cycles.
            repeat_count = 4 if mode == "wave" else 2
            elapsed_ms = elapsed * 1000.0
            if elapsed_ms >= spec.total_duration_ms * repeat_count:
                self._manual_mode = None
                return self._resolve_auto_locked(dx_to_cursor, dy_to_cursor, ts)
            frame_idx = resolve_frame_index(spec, elapsed, loop_override=True)
            return RenderDecision(mode, frame_idx, f"preview:{mode}")

        frame_idx = resolve_frame_index(spec, elapsed)
        return RenderDecision(mode, frame_idx, f"preview:{mode}")

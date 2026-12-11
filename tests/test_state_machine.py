"""Unit tests for Clover state machine: 16-dir look, hysteresis, errors, and priority."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clover_pet.state_machine import (  # noqa: E402
    REVIEW_HOLD_SECONDS,
    TASK_FAILED_HOLD_SECONDS,
    TOOL_FLINCH_SECONDS,
    CloverStateMachine,
    compute_look_sector,
)


class StateMachineTests(unittest.TestCase):
    def test_16_direction_sectors_clockwise_from_up(self) -> None:
        self.assertEqual(compute_look_sector(0, -100), 0)    # 0 deg: straight up
        self.assertEqual(compute_look_sector(41, -100), 1)   # ~22.3 deg
        self.assertEqual(compute_look_sector(100, -100), 2)  # 45 deg: up-right
        self.assertEqual(compute_look_sector(100, 0), 4)     # 90 deg: right
        self.assertEqual(compute_look_sector(100, 100), 6)   # 135 deg: down-right
        self.assertEqual(compute_look_sector(0, 100), 8)     # 180 deg: down
        self.assertEqual(compute_look_sector(-100, 100), 10) # 225 deg: down-left
        self.assertEqual(compute_look_sector(-100, 0), 12)   # 270 deg: left
        self.assertEqual(compute_look_sector(-100, -100), 14) # 315 deg: up-left
        self.assertEqual(compute_look_sector(-10, -100), 0)  # wraps cleanly near 354 deg

    def test_idle_look_close_and_far_pointer_hysteresis(self) -> None:
        sm = CloverStateMachine(
            close_enter_px=42.0,
            close_exit_px=54.0,
            far_enter_px=320.0,
            far_exit_px=360.0,
        )
        # Starts idle when cursor is very close
        self.assertEqual(sm.step(10, 0, now=1.0).animation_name, "idle")

        # Inside inner hysteresis band (48px < 54px exit): stays idle
        self.assertEqual(sm.step(48, 0, now=1.1).animation_name, "idle")

        # Moves into the look ring (100px in [54, 320]): looks right (sector 4)
        self.assertEqual(sm.step(100, 0, now=1.2).animation_name, "look_4")

        # Moves back to 48px (> 42px inner enter): keeps looking without jitter
        self.assertEqual(sm.step(48, 0, now=1.3).animation_name, "look_4")

        # Moves close to center (30px <= 42px): returns to idle
        self.assertEqual(sm.step(30, 0, now=1.4).animation_name, "idle")

        # Re-enter look ring at 200px, then move into outer hysteresis band (340px < 360px)
        self.assertEqual(sm.step(200, 0, now=1.5).animation_name, "look_4")
        self.assertEqual(sm.step(340, 0, now=1.6).animation_name, "look_4")

        # Beyond outer exit (400px >= 360px): returns to idle
        self.assertEqual(sm.step(400, 0, now=1.7).animation_name, "idle")

        # Moving from far away into outer band (340px > 320px enter) stays idle until <= 320px
        self.assertEqual(sm.step(340, 0, now=1.8).animation_name, "idle")
        self.assertEqual(sm.step(280, 0, now=1.9).animation_name, "look_4")

        # Periodic same-direction blink triggers for 300 ms (2.90s..3.20s) without changing sector
        self.assertEqual(sm.step(280, 0, now=4.75).animation_name, "look_4")
        self.assertEqual(sm.step(0, -280, now=4.95).animation_name, "look_blink_0")
        self.assertEqual(sm.step(0, -280, now=5.15).animation_name, "look_0")

    def test_cursor_tracking_inactivity_timeout_and_reset_on_move(self) -> None:
        sm = CloverStateMachine(
            close_enter_px=42.0,
            close_exit_px=54.0,
            far_enter_px=320.0,
            far_exit_px=360.0,
            look_timeout_s=20.0,
        )
        # Cursor enters look ring at t=1.0
        self.assertEqual(sm.step(200, 0, now=1.0).animation_name, "look_4")

        # Stillness for 15s keeps looking; moving cursor at t=16.0 resets the 20s timer
        self.assertEqual(sm.step(200, 0, now=16.0).animation_name, "look_4")
        self.assertEqual(sm.step(210, 0, now=16.5).animation_name, "look_4")

        # 19.9s after the move at t=16.5 (t=36.4): still actively looking (not timed out at t=21.0!)
        self.assertIn(sm.step(210, 0, now=36.4).animation_name, ("look_4", "look_blink_4"))

        # At 20.0s of continuous stillness (t=36.5): times out and returns to idle
        self.assertEqual(sm.step(210, 0, now=36.5).animation_name, "idle")
        self.assertEqual(sm.step(210, 0, now=40.0).animation_name, "idle")

        # Moving cursor again immediately wakes tracking back up
        self.assertEqual(sm.step(210, 20, now=40.5).animation_name, "look_4")

    def test_recoverable_tool_error_vs_actual_task_failure(self) -> None:
        sm = CloverStateMachine()
        # Agent starts working and hits a failing tool call
        sm.handle_hook_event({"hookEventName": "PreInvocation", "conversationId": "c1"}, now=10.0)
        self.assertEqual(sm.step(200, 0, now=10.1).animation_name, "working")

        sm.handle_hook_event(
            {"hookEventName": "PostToolUse", "conversationId": "c1", "toolCall": {"name": "run_command"}, "error": "exit status 1"},
            now=11.0,
        )
        self.assertEqual(sm.step(200, 0, now=11.1).animation_name, "failed")

        # Agent recovers via next PreInvocation before or after flinch window
        sm.handle_hook_event({"hookEventName": "PreInvocation", "conversationId": "c1"}, now=11.3)
        self.assertEqual(sm.step(200, 0, now=11.4).animation_name, "working")

        # Even if no immediate PreInvocation follows, tool_flinch auto-recovers to working
        sm.handle_hook_event(
            {"hookEventName": "PostToolUse", "conversationId": "c1", "toolCall": {"name": "read_file"}, "error": "ENOENT"},
            now=12.0,
        )
        self.assertEqual(sm.step(200, 0, now=12.0 + TOOL_FLINCH_SECONDS + 0.1).animation_name, "working")

        # Clean turn completion -> review, then idle
        sm.handle_hook_event(
            {"hookEventName": "Stop", "conversationId": "c1", "terminationReason": "NO_TOOL_CALL", "error": ""},
            now=14.0,
        )
        self.assertEqual(sm.step(200, 0, now=14.5).animation_name, "review")
        self.assertEqual(sm.step(200, 0, now=14.0 + REVIEW_HOLD_SECONDS + 0.1).animation_name, "look_4")

        # Actual task failure at Stop -> sustained failed state for TASK_FAILED_HOLD_SECONDS
        sm.handle_hook_event(
            {"hookEventName": "Stop", "conversationId": "c1", "terminationReason": "ERROR", "error": "Execution failed"},
            now=30.0,
        )
        self.assertEqual(sm.step(200, 0, now=35.0).animation_name, "failed")
        self.assertEqual(sm.step(200, 0, now=30.0 + TASK_FAILED_HOLD_SECONDS + 0.1).animation_name, "look_4")

    def test_waiting_for_ask_question_and_multi_conversation_priority(self) -> None:
        sm = CloverStateMachine()
        sm.handle_hook_event({"hookEventName": "PreInvocation", "conversationId": "c1"}, now=1.0)
        sm.handle_hook_event(
            {"hookEventName": "PreToolUse", "conversationId": "c2", "toolCall": {"name": "ask_question"}},
            now=2.0,
        )
        # c2 waiting has higher priority than c1 working
        self.assertEqual(sm.step(200, 0, now=2.1).animation_name, "waiting")

        # Once user answers c2, c1 working takes over
        sm.handle_hook_event(
            {"hookEventName": "PostToolUse", "conversationId": "c2", "toolCall": {"name": "ask_question"}, "error": ""},
            now=3.0,
        )
        sm.handle_hook_event(
            {"hookEventName": "Stop", "conversationId": "c2", "terminationReason": "NO_TOOL_CALL", "error": ""},
            now=3.2,
        )
        self.assertEqual(sm.step(200, 0, now=3.3).animation_name, "working")

    def test_drag_direction_and_manual_one_shot_return(self) -> None:
        sm = CloverStateMachine()
        sm.set_dragging(True, dx=-5.0, now=1.0)
        self.assertEqual(sm.step(200, 0, now=1.1).animation_name, "run_left")
        sm.set_dragging(True, dx=6.0, now=1.2)
        self.assertEqual(sm.step(200, 0, now=1.3).animation_name, "run_right")
        sm.set_dragging(False, now=1.4)
        self.assertEqual(sm.step(200, 0, now=1.5).animation_name, "look_4")

        # Wave plays 4 cycles (4 * 700 ms = 2.80 s) then returns to auto
        sm.trigger_preview("wave", now=5.0)
        self.assertEqual(sm.step(200, 0, now=5.1).animation_name, "wave")
        self.assertEqual(sm.step(200, 0, now=7.75).animation_name, "wave")
        self.assertEqual(sm.step(200, 0, now=7.85).animation_name, "look_4")


if __name__ == "__main__":
    unittest.main()

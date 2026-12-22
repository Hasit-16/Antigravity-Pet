"""Loopback HTTP listener for Antigravity hook events and the V2 Pet Manager API."""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import unquote

from .autostart import set_autostart
from .chimes import play_chime
from .config import PetConfig, config_dir
from .pet_manager_ui import PET_MANAGER_HTML
from .pets import PetLibrary
from .state_machine import PetStateMachine
from .updater import check_for_updates, launch_restarted_pet, listen_for_update_events, pull_updates


def runtime_file_path() -> Path:
    """Return path where the active loopback port and PID are recorded."""
    return config_dir() / "runtime.json"


class PetHTTPServer:
    """Background daemon HTTP server bound strictly to 127.0.0.1."""

    def __init__(
        self,
        state_machine: PetStateMachine,
        port: int = 47821,
        on_command: Callable[[str], None] | None = None,
        config: PetConfig | None = None,
        pet_library: PetLibrary | None = None,
    ) -> None:
        self._state_machine = state_machine
        self._requested_port = port
        self._on_command = on_command
        self._config = config or PetConfig.load()
        self._pets = pet_library or PetLibrary()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self.actual_port: int = port
        self._update_status: dict = {
            "checked": False,
            "available": False,
            "behind": 0,
            "local": "",
            "remote": "",
            "error": "",
        }

    def start(self) -> int:
        """Bind loopback port, write runtime metadata, and start serving in a daemon thread."""
        state_machine = self._state_machine
        on_command = self._on_command
        config = self._config
        pets = self._pets
        update_status = self._update_status

        def _refresh_update_status() -> dict:
            res = check_for_updates(timeout_s=4.0)
            update_status.clear()
            update_status.update(res)
            if res.get("available") and on_command is not None:
                on_command("update_available")
            return dict(update_status)

        def _notify_reload() -> None:
            if on_command is not None:
                on_command("reload_config")

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def _send_json(self, status: int, body: dict | list) -> None:
                self._send_bytes(status, "application/json", json.dumps(body).encode("utf-8"))

            def _read_json(self) -> dict | None:
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return None
                if length <= 0:
                    return {}
                raw = self.rfile.read(min(length, 20 * 1024 * 1024))
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return None
                return parsed if isinstance(parsed, dict) else None

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path == "/health":
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "status": state_machine.current_status(),
                            "statusLabel": state_machine.status_label(),
                        },
                    )
                    return

                if path in ("/", "/ui"):
                    self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", PET_MANAGER_HTML.encode("utf-8"))
                    return

                if path == "/api/state":
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "config": asdict(config),
                            "resolvedRadii": list(config.resolved_look_radii()),
                            "pets": [p.to_dict() for p in pets.list_pets()],
                            "status": state_machine.current_status(),
                            "statusLabel": state_machine.status_label(),
                            "update": dict(update_status),
                        },
                    )
                    return

                if path == "/api/pets":
                    self._send_json(HTTPStatus.OK, [p.to_dict() for p in pets.list_pets()])
                    return

                if path.startswith("/api/pets/") and path.endswith("/sprite"):
                    pet_id = unquote(path[len("/api/pets/") : -len("/sprite")])
                    profile = pets.get_pet(pet_id)
                    sprite_file = Path(profile.sprite_path)
                    if sprite_file.exists():
                        self._send_bytes(HTTPStatus.OK, "image/png", sprite_file.read_bytes())
                        return
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "sprite_not_found"})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                payload = self._read_json()
                if payload is None:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_json"})
                    return

                if path == "/event":
                    agg = state_machine.handle_hook_event(payload)
                    self._send_json(HTTPStatus.OK, {"ok": True, "state": agg})
                    return

                if path == "/preview":
                    mode = str(payload.get("mode") or "auto")
                    state_machine.trigger_preview(mode)
                    self._send_json(HTTPStatus.OK, {"ok": True, "mode": mode})
                    return

                if path == "/command":
                    action = str(payload.get("action") or "")
                    if on_command is not None and action:
                        on_command(action)
                    self._send_json(HTTPStatus.OK, {"ok": True, "action": action})
                    return

                if path == "/api/chime":
                    kind = str(payload.get("kind") or "review")
                    played = play_chime(kind)
                    self._send_json(HTTPStatus.OK, {"ok": played, "kind": kind})
                    return

                if path == "/api/update/check":
                    self._send_json(HTTPStatus.OK, _refresh_update_status())
                    return

                if path == "/api/update/apply":
                    res = pull_updates(timeout_s=8.0)
                    if res.get("ok"):
                        update_status["available"] = False
                        update_status["behind"] = 0

                        def _deferred_restart() -> None:
                            launch_restarted_pet(delay_s=0.6)
                            if on_command is not None:
                                on_command("quit")

                        threading.Timer(0.15, _deferred_restart).start()
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/settings":
                    _apply_settings_patch(config, payload)
                    _notify_reload()
                    self._send_json(HTTPStatus.OK, {"ok": True, "config": asdict(config)})
                    return

                if path == "/api/pets":
                    profile = pets.save_pet(
                        name=str(payload.get("name") or "Custom Pet"),
                        pet_id=payload.get("pet_id") or None,
                        columns=int(payload.get("columns") or 8),
                        rows=int(payload.get("rows") or 11),
                        look_start_row=int(payload.get("look_start_row") if payload.get("look_start_row") is not None else 9),
                        look_count=int(payload.get("look_count") if payload.get("look_count") is not None else 16),
                        animations=payload.get("animations"),
                        png_data_url=payload.get("png_data_url"),
                        svg_text=payload.get("svg_text"),
                    )
                    config.active_pet_id = profile.pet_id
                    config.save()
                    _notify_reload()
                    self._send_json(HTTPStatus.OK, {"ok": True, "pet": profile.to_dict()})
                    return

                if path.startswith("/api/pets/") and path.endswith("/activate"):
                    pet_id = unquote(path[len("/api/pets/") : -len("/activate")])
                    profile = pets.get_pet(pet_id)
                    config.active_pet_id = profile.pet_id
                    config.timing_overrides = {}
                    config.save()
                    _notify_reload()
                    self._send_json(HTTPStatus.OK, {"ok": True, "activePetId": profile.pet_id})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

            def do_DELETE(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path.startswith("/api/pets/"):
                    pet_id = unquote(path[len("/api/pets/") :])
                    deleted = pets.delete_pet(pet_id)
                    if deleted and config.active_pet_id == pet_id:
                        config.active_pet_id = "madanyu"
                        config.save()
                        _notify_reload()
                    self._send_json(HTTPStatus.OK, {"ok": deleted})
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        class ReusableThreadingHTTPServer(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        try:
            self._server = ReusableThreadingHTTPServer(("127.0.0.1", self._requested_port), Handler)
        except OSError:
            self._server = ReusableThreadingHTTPServer(("127.0.0.1", 0), Handler)

        self.actual_port = int(self._server.server_address[1])
        self._write_runtime_file()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        threading.Thread(target=_refresh_update_status, daemon=True).start()
        threading.Thread(
            target=listen_for_update_events,
            args=(_refresh_update_status, self._stop_event),
            daemon=True,
        ).start()
        return self.actual_port

    def stop(self) -> None:
        """Stop the HTTP server and remove runtime metadata."""
        self._stop_event.set()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        self._remove_runtime_file()

    def _write_runtime_file(self) -> None:
        path = runtime_file_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"port": self.actual_port, "pid": os.getpid()}, indent=2),
            encoding="utf-8",
        )

    def _remove_runtime_file(self) -> None:
        path = runtime_file_path()
        try:
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("pid") == os.getpid():
                    path.unlink()
        except (OSError, json.JSONDecodeError):
            pass


def _apply_settings_patch(config: PetConfig, patch: dict) -> None:
    """Validate and apply live V2 configuration updates from Pet Manager."""
    if "frame_width" in patch and patch["frame_width"] is not None:
        w = max(64, min(288, int(patch["frame_width"])))
        config.frame_width = w
        config.frame_height = round(w * 208 / 192)
    if "visibility_mode" in patch and patch["visibility_mode"] in ("always", "antigravity_only"):
        config.visibility_mode = patch["visibility_mode"]
    if "ui_mode" in patch and patch["ui_mode"] in ("basic", "developer"):
        config.ui_mode = patch["ui_mode"]
    if "always_on_top" in patch:
        config.always_on_top = bool(patch["always_on_top"])
    if "follow_ide" in patch:
        config.follow_ide = bool(patch["follow_ide"])
    if "double_click_action" in patch and patch["double_click_action"] in ("wave", "jump", "alternate"):
        config.double_click_action = patch["double_click_action"]
    if "tooltip_enabled" in patch:
        config.tooltip_enabled = bool(patch["tooltip_enabled"])
    if "edge_smoothing" in patch:
        config.edge_smoothing = bool(patch["edge_smoothing"])
    if "sound_enabled" in patch:
        config.sound_enabled = bool(patch["sound_enabled"])
    if "autostart" in patch:
        desired = bool(patch["autostart"])
        set_autostart(desired)
        config.autostart = desired
    if "timing_overrides" in patch and isinstance(patch["timing_overrides"], dict):
        config.timing_overrides = patch["timing_overrides"]
    for key in ("close_enter_px", "close_exit_px", "far_enter_px", "far_exit_px"):
        if key in patch:
            val = patch[key]
            setattr(config, key, None if val is None else float(val))
    config.save()

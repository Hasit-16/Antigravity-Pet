"""Loopback HTTP listener for receiving Antigravity hook events and local commands."""

from __future__ import annotations

import json
import os
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from .config import config_dir
from .state_machine import CloverStateMachine


def runtime_file_path() -> Path:
    """Return path where the active loopback port and PID are recorded."""
    return config_dir() / "runtime.json"


class CloverHTTPServer:
    """Background daemon HTTP server bound strictly to 127.0.0.1."""

    def __init__(
        self,
        state_machine: CloverStateMachine,
        port: int = 47821,
        on_command: Callable[[str], None] | None = None,
    ) -> None:
        self._state_machine = state_machine
        self._requested_port = port
        self._on_command = on_command
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.actual_port: int = port

    def start(self) -> int:
        """Bind loopback port, write runtime metadata, and start serving in a daemon thread."""
        state_machine = self._state_machine
        on_command = self._on_command

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def _send_json(self, status: int, body: dict) -> None:
                raw = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _read_json(self) -> dict | None:
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return None
                if length <= 0:
                    return {}
                raw = self.rfile.read(min(length, 1024 * 256))
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return None
                return parsed if isinstance(parsed, dict) else None

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/health":
                    self._send_json(
                        HTTPStatus.OK,
                        {"ok": True, "status": state_machine.current_status()},
                    )
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                payload = self._read_json()
                if payload is None:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_json"})
                    return

                if self.path == "/event":
                    agg = state_machine.handle_hook_event(payload)
                    self._send_json(HTTPStatus.OK, {"ok": True, "state": agg})
                    return

                if self.path == "/preview":
                    mode = str(payload.get("mode") or "auto")
                    state_machine.trigger_preview(mode)
                    self._send_json(HTTPStatus.OK, {"ok": True, "mode": mode})
                    return

                if self.path == "/command":
                    action = str(payload.get("action") or "")
                    if on_command is not None and action:
                        on_command(action)
                    self._send_json(HTTPStatus.OK, {"ok": True, "action": action})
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
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.actual_port

    def stop(self) -> None:
        """Stop the HTTP server and remove runtime metadata."""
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

"""Unit tests for GitHub repo update checking and fast-forward pulling."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from antigravity_pet.updater import (  # noqa: E402
    check_for_updates,
    listen_for_update_events,
    pull_updates,
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True)


class UpdaterTests(unittest.TestCase):
    def test_check_and_pull_updates_fast_forward(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote = root / "remote.git"
            seed = root / "seed"
            clone = root / "clone"

            _git(root, "init", "--bare", str(remote))
            _git(root, "clone", str(remote), str(seed))
            _git(seed, "config", "user.email", "test@example.com")
            _git(seed, "config", "user.name", "Test")
            (seed / "hello.txt").write_text("v1\n", encoding="utf-8")
            _git(seed, "add", "hello.txt")
            _git(seed, "commit", "-m", "init")
            _git(seed, "push", "origin", "HEAD:main")
            _git(remote, "symbolic-ref", "HEAD", "refs/heads/main")

            _git(root, "clone", str(remote), str(clone))
            status_clean = check_for_updates(clone)
            self.assertTrue(status_clean["checked"])
            self.assertFalse(status_clean["available"])

            (seed / "hello.txt").write_text("v2\n", encoding="utf-8")
            _git(seed, "add", "hello.txt")
            _git(seed, "commit", "-m", "v2")
            _git(seed, "push", "origin", "HEAD:main")

            status_behind = check_for_updates(clone)
            self.assertTrue(status_behind["checked"])
            self.assertTrue(status_behind["available"])
            self.assertEqual(status_behind["behind"], 1)

            pull_res = pull_updates(clone)
            self.assertTrue(pull_res["ok"])
            self.assertTrue(pull_res["updated"])
            self.assertEqual((clone / "hello.txt").read_text(encoding="utf-8"), "v2\n")

    def test_listen_for_update_events_triggers_only_on_message(self) -> None:
        triggered = threading.Event()
        calls: list[int] = []

        class SSEHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'data: {"event":"open"}\n\n')
                self.wfile.write(b'data: {"event":"keepalive"}\n\n')
                self.wfile.write(b'data: {"event":"message","message":"commit:abc1234"}\n\n')
                self.wfile.flush()

        srv = HTTPServer(("127.0.0.1", 0), SSEHandler)
        port = srv.server_address[1]
        srv_thread = threading.Thread(target=srv.handle_request, daemon=True)
        srv_thread.start()

        stop_event = threading.Event()

        def _on_push() -> None:
            calls.append(1)
            triggered.set()
            stop_event.set()

        try:
            listener = threading.Thread(
                target=listen_for_update_events,
                args=(_on_push, stop_event, f"http://127.0.0.1:{port}/sse"),
                daemon=True,
            )
            listener.start()
            self.assertTrue(triggered.wait(timeout=3.0))
            listener.join(timeout=2.0)
            self.assertEqual(len(calls), 1)
        finally:
            stop_event.set()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

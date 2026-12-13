"""Unit tests for GitHub repo update checking and fast-forward pulling."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from antigravity_pet.updater import check_for_updates, pull_updates  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()

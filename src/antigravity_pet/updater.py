"""GitHub repo update check, fast-forward pull on launch, and silent restart."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

from .config import project_root
from .hooks import resolve_pythonw

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
DETACHED_PROCESS = 0x00000008 if os.name == "nt" else 0


def _run_quiet(args: list[str], cwd: Path, timeout_s: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout_s,
        creationflags=CREATE_NO_WINDOW,
        check=False,
    )


def _file_sha256(path: Path) -> str:
    if not path.exists():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_git_repo(repo_dir: Path | None = None) -> bool:
    """Return True if `repo_dir` is inside a git working tree."""
    root = repo_dir or project_root()
    return (root / ".git").exists()


def check_for_updates(repo_dir: Path | None = None, timeout_s: float = 4.0) -> dict:
    """Fetch remote refs quietly and report whether commits are available to pull."""
    root = repo_dir or project_root()
    base = {
        "checked": False,
        "available": False,
        "behind": 0,
        "local": "",
        "remote": "",
        "error": "",
    }
    if not is_git_repo(root):
        base["error"] = "not_a_git_repo"
        return base

    try:
        fetch = _run_quiet(["git", "fetch", "--quiet"], root, timeout_s)
        if fetch.returncode != 0:
            base["error"] = (fetch.stderr or fetch.stdout or "fetch_failed").strip()
            return base

        local_res = _run_quiet(["git", "rev-parse", "--short", "HEAD"], root, timeout_s)
        local_sha = local_res.stdout.strip() if local_res.returncode == 0 else ""

        upstream_ref = "@{u}"
        remote_res = _run_quiet(["git", "rev-parse", "--short", upstream_ref], root, timeout_s)
        if remote_res.returncode != 0:
            upstream_ref = "origin/main"
            remote_res = _run_quiet(["git", "rev-parse", "--short", upstream_ref], root, timeout_s)
        if remote_res.returncode != 0:
            base["error"] = "no_upstream"
            return base
        remote_sha = remote_res.stdout.strip()

        count_res = _run_quiet(["git", "rev-list", "--count", f"HEAD..{upstream_ref}"], root, timeout_s)
        behind = int(count_res.stdout.strip()) if count_res.returncode == 0 and count_res.stdout.strip().isdigit() else 0
        return {
            "checked": True,
            "available": behind > 0,
            "behind": behind,
            "local": local_sha,
            "remote": remote_sha,
            "error": "",
        }
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        base["error"] = str(exc)
        return base


def pull_updates(repo_dir: Path | None = None, timeout_s: float = 5.0) -> dict:
    """Run `git pull --ff-only` quietly; reinstall requirements if `requirements.txt` changed."""
    root = repo_dir or project_root()
    if not is_git_repo(root):
        return {"ok": False, "updated": False, "requirements_changed": False, "before": "", "after": "", "message": "Not a git repo"}

    req_path = root / "requirements.txt"
    req_before = _file_sha256(req_path)

    try:
        before_res = _run_quiet(["git", "rev-parse", "--short", "HEAD"], root, timeout_s)
        before_sha = before_res.stdout.strip() if before_res.returncode == 0 else ""

        pull_res = _run_quiet(["git", "pull", "--ff-only", "--quiet"], root, timeout_s)
        if pull_res.returncode != 0:
            msg = (pull_res.stderr or pull_res.stdout or "git pull skipped").strip()
            return {
                "ok": False,
                "updated": False,
                "requirements_changed": False,
                "before": before_sha,
                "after": before_sha,
                "message": msg,
            }

        after_res = _run_quiet(["git", "rev-parse", "--short", "HEAD"], root, timeout_s)
        after_sha = after_res.stdout.strip() if after_res.returncode == 0 else before_sha
        updated = bool(before_sha and after_sha and before_sha != after_sha)

        req_after = _file_sha256(req_path)
        req_changed = bool(req_before != req_after and req_path.exists())
        if req_changed:
            _run_quiet(
                [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(req_path)],
                root,
                max(timeout_s, 30.0),
            )

        return {
            "ok": True,
            "updated": updated,
            "requirements_changed": req_changed,
            "before": before_sha,
            "after": after_sha,
            "message": "Updated" if updated else "Already up to date",
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "ok": False,
            "updated": False,
            "requirements_changed": False,
            "before": "",
            "after": "",
            "message": str(exc),
        }


def launch_restarted_pet(repo_dir: Path | None = None, delay_s: float = 0.6) -> None:
    """Spawn a fresh detached instance of `launch_pet.pyw --skip-update` after a short delay."""
    root = repo_dir or project_root()
    pyw = resolve_pythonw()
    launcher = root / "launch_pet.pyw"
    subprocess.Popen(
        [str(pyw), str(launcher), "--skip-update", f"--delay={delay_s}"],
        cwd=str(root),
        creationflags=DETACHED_PROCESS | CREATE_NO_WINDOW,
        close_fds=True,
    )

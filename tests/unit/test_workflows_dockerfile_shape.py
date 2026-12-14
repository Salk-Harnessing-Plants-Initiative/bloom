"""Shape guard for services/workflows' Dockerfile.

The image installs exactly the versions in uv.lock, hash-checked, with a
digest-pinned uv, so an upstream release cannot change it unreviewed. An
unlocked `uv pip install .` once let a broken FastAPI release fail every
request in the mail and workflows services.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent.parent
SERVICE = REPO_ROOT / "services" / "workflows"
DOCKERFILE = SERVICE / "Dockerfile"
UV_LOCK = SERVICE / "uv.lock"
_PROJECT_INSTALL = r"\buv pip install\b[^|&;]*\s(\.|pyproject\.toml)(\s|$)"


def _instructions() -> list[tuple[str, str]]:
    """(INSTRUCTION, rest) per instruction, with line continuations joined."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    joined = re.sub(r"\\\r?\n", " ", text)
    out = []
    for line in joined.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        instr, _, rest = stripped.partition(" ")
        out.append((instr.upper(), rest.strip()))
    return out


def _runs() -> list[str]:
    return [rest for instr, rest in _instructions() if instr == "RUN"]


def _install_index() -> int:
    for i, (instr, rest) in enumerate(_instructions()):
        if instr == "RUN" and "uv export" in rest:
            return i
    pytest.fail("no RUN installs from `uv export`")


def test_uv_binary_is_copied_in_digest_pinned():
    copies = [rest for instr, rest in _instructions() if instr == "COPY"]
    assert any(
        re.match(r"--from=ghcr\.io/astral-sh/uv:[^\s@]+@sha256:[a-f0-9]{64}\s", c)
        for c in copies
    ), "uv must be copied from a digest-pinned ghcr.io/astral-sh/uv image"


def test_no_pip_install_of_anything():
    for run in _runs():
        assert not re.search(r"(?<!uv )\bpip3? install\b", run), run


def test_lockfile_is_copied_before_the_install():
    instrs = _instructions()
    lock_copies = [
        i
        for i, (instr, rest) in enumerate(instrs)
        if instr == "COPY" and "uv.lock" in rest.split()
    ]
    assert lock_copies, "uv.lock is never copied into the image"
    assert lock_copies[0] < _install_index()


def test_install_is_frozen_and_hash_checked():
    install = _instructions()[_install_index()][1]
    assert re.search(r"uv export\b[^|]*--(frozen|locked)\b", install)
    assert re.search(r"\|\s*uv pip install\b.*--require-hashes", install)


def test_no_install_from_the_project_itself():
    for run in _runs():
        assert not re.search(_PROJECT_INSTALL, run), run


def test_pipefail_is_set_before_the_install():
    instrs = _instructions()
    shells = [
        i
        for i, (instr, rest) in enumerate(instrs)
        if instr == "SHELL" and "pipefail" in rest
    ]
    assert shells, "no SHELL sets pipefail; a failed export would install nothing"
    assert shells[0] < _install_index()


def test_uv_lock_stays_git_tracked():
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", str(UV_LOCK)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

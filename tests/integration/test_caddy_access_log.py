"""Live assertion: Caddy logs each request as JSON with its duration, and no
credential sent through it reaches the container log.

Config-shape counterpart: tests/unit/test_caddy_access_log.py.

Random values are sent as query credentials and the apikey header, and through
`/verify`, a public route that redirects with its `token` in `Location`. The
whole caddy container log since the requests must hold none of them.

Caddy's own error log (`log default`) is only checked by the config-shape test:
these requests produce no error line, and a Caddy-side 5xx can't be forced here.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime

import pytest

pytestmark = pytest.mark.integration

IN_CI = os.environ.get("GITHUB_ACTIONS") == "true"


def _unavailable(reason: str):
    """Fail in CI, where the stack is always up; skip on a laptop without it."""
    if IN_CI:
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture(scope="module")
def caddy_container() -> str:
    if shutil.which("docker") is None:
        _unavailable("docker is not installed")
    result = subprocess.run(
        ["docker", "ps", "-q", "--filter", "label=com.docker.compose.service=caddy"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        _unavailable(f"docker is not reachable: {result.stderr.strip()}")
    ids = result.stdout.split()
    if len(ids) != 1:
        _unavailable(f"expected one running caddy container, found {len(ids)}")
    return ids[0]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(base_url: str, path: str, headers: dict[str, str] | None = None) -> int:
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(f"{base_url}{path}", headers=headers or {})
    try:
        with opener.open(request, timeout=15) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


def _logs_since(container: str, since: str) -> str:
    result = subprocess.run(
        ["docker", "logs", "--since", since, container],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return result.stdout + result.stderr


def _access_lines(raw: str) -> list[dict]:
    lines = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and str(entry.get("logger", "")).startswith(
            "http.log.access"
        ):
            lines.append(entry)
    return lines


@pytest.fixture(scope="module")
def logged(caddy_container, base_url):
    """Send the credential-carrying requests; return (secrets, raw log, access lines)."""
    secrets = {
        name: uuid.uuid4().hex
        for name in ("token", "apikey", "code", "header", "verify")
    }
    since = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    time.sleep(1)  # --since has one-second resolution

    marker = uuid.uuid4().hex
    _get(
        base_url,
        f"/api/storage/v1/object/sign/{marker}/x.png"
        f"?token={secrets['token']}&apikey={secrets['apikey']}&code={secrets['code']}",
        {"apikey": secrets["header"]},
    )
    verify_status = _get(
        base_url, f"/verify?token={secrets['verify']}&type=recovery&m={marker}"
    )
    assert 300 <= verify_status < 400, f"/verify did not redirect ({verify_status})"

    deadline = time.monotonic() + 15
    while True:
        raw = _logs_since(caddy_container, since)
        lines = _access_lines(raw)
        uris = [entry.get("request", {}).get("uri", "") for entry in lines]
        if any(f"/{marker}/" in uri for uri in uris) and any(
            uri.startswith("/verify") and marker in uri for uri in uris
        ):
            return secrets, raw, lines, marker
        if time.monotonic() > deadline:
            pytest.fail(
                f"access lines for the test requests never appeared; uris seen: {uris}"
            )
        time.sleep(1)


def test_each_request_is_logged_with_status_and_duration(logged):
    _, _, lines, marker = logged
    entry = next(e for e in lines if f"/{marker}/" in e["request"]["uri"])
    assert isinstance(entry.get("status"), int)
    assert isinstance(entry.get("duration"), (int, float))


def test_query_credentials_are_redacted_but_keys_kept(logged):
    _, _, lines, marker = logged
    uri = next(e for e in lines if f"/{marker}/" in e["request"]["uri"])["request"][
        "uri"
    ]
    for key in ("token", "apikey", "code"):
        assert f"{key}=REDACTED" in uri, uri


def test_redirect_target_is_redacted(logged):
    _, _, lines, marker = logged
    entry = next(
        e
        for e in lines
        if e["request"]["uri"].startswith("/verify") and marker in e["request"]["uri"]
    )
    # Caddy's replace filter writes a plain string in place of the header's value list.
    assert entry.get("resp_headers", {}).get("Location") == "REDACTED"


def test_no_credential_appears_anywhere_in_the_log(logged):
    secrets, raw, _, _ = logged
    leaked = [name for name, value in secrets.items() if value in raw]
    assert not leaked, f"credentials found in the caddy log: {leaked}"

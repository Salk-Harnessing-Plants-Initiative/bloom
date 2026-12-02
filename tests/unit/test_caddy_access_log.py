"""Config-shape tests for Caddy's per-request access log.

The public site block logs every request as one JSON line on stdout, so slow
pages can be timed at the edge (`duration`). Credentials that ride in query
strings (signed storage URLs' `token`, Realtime's `apikey`), the `apikey`
header and redirect targets are redacted, in the access log and in Caddy's
own log. The container's log is size-capped and never blocks requests.

Live counterpart: tests/integration/test_caddy_access_log.py.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from tests.unit._caddyfile_helpers import block_after, site_block, strip_comments, text

REPO_ROOT = Path(__file__).resolve().parents[2]
PROD_COMPOSE = REPO_ROOT / "docker-compose.prod.yml"

REDACTED_QUERY_KEYS = [
    "token",
    "token_hash",
    "apikey",
    "access_token",
    "refresh_token",
    "code",
]


def _site() -> str:
    site = site_block(strip_comments(text()))
    assert site is not None, "no {$CADDY_SITE_ADDRESSES} site block"
    return site


def _log_block() -> str:
    log = block_after(_site(), r"(?m)^\s*log\b")
    assert log is not None, "site block has no `log { ... }` directive"
    return log


def _default_log_block() -> str:
    log = block_after(strip_comments(text()), r"(?m)^\s*log\s+default\b")
    assert log is not None, "no global `log default { ... }` block"
    return log


def _assert_query_keys_redacted(log: str) -> None:
    query = block_after(log, r"request>uri\s+query\b")
    assert query is not None, "no `request>uri query { ... }` filter"
    for key in REDACTED_QUERY_KEYS:
        assert re.search(rf"(?m)^\s*replace\s+{key}\s+REDACTED\s*$", query), key


def _assert_field_redacted(log: str, field: str) -> None:
    assert re.search(
        rf"(?m)^\s*{re.escape(field)}\s+replace\s+REDACTED\s*$", log
    ), field


def test_site_block_logs_to_stdout():
    assert re.search(r"(?m)^\s*output\s+stdout\s*$", _log_block())


def test_site_block_has_one_log():
    assert len(re.findall(r"(?m)^\s*log\b", _site())) == 1


def test_log_is_json():
    log = _log_block()
    assert re.search(r"(?m)^\s*format\s+filter\b", log)
    assert re.search(r"(?m)^\s*wrap\s+json\s*$", log)


def test_access_log_level_is_not_raised():
    # INFO is where Caddy writes access lines; a higher level would drop them.
    assert not re.search(r"(?m)^\s*level\b", _log_block())


def test_credential_query_values_are_redacted():
    _assert_query_keys_redacted(_log_block())


def test_apikey_header_is_redacted():
    # Caddy already redacts Authorization and Cookie; Supabase's apikey header is ours to cover.
    _assert_field_redacted(_log_block(), "request>headers>Apikey")


def test_redirect_target_is_redacted():
    # Signed JBrowse file URLs and auth redirects (incl. #access_token) travel in Location.
    _assert_field_redacted(_log_block(), "resp_headers>Location")


def test_default_log_redacts_the_same_request_values():
    # Error lines and proxy warnings carry the request but bypass the site log's filter.
    default = _default_log_block()
    assert re.search(r"(?m)^\s*wrap\s+json\s*$", default)
    _assert_query_keys_redacted(default)
    _assert_field_redacted(default, "request>headers>Apikey")
    _assert_field_redacted(default, "request>headers>X-Bloom-Tunnel")


def test_nothing_turns_redaction_or_access_logging_off():
    caddyfile = strip_comments(text())
    for directive in (
        "log_credentials",
        "log_skip",
        "skip_log",
    ):
        assert directive not in caddyfile, directive
    assert not re.search(r"exclude\s+http\.log\.access", caddyfile)


def test_tunnel_entrance_is_not_logged():
    # Regression guard: the tunnel entrance has no access log on purpose.
    tunnel = block_after(strip_comments(text()), r"(?m)^:8880\b")
    assert tunnel is not None
    assert not re.search(r"(?m)^\s*log\b", tunnel)


def test_caddy_container_log_is_capped_and_non_blocking():
    caddy = yaml.safe_load(PROD_COMPOSE.read_text(encoding="utf-8"))["services"][
        "caddy"
    ]
    logging = caddy.get("logging") or {}
    assert logging.get("driver") == "json-file"
    assert logging.get("options") == {
        "mode": "non-blocking",
        "max-buffer-size": "4m",
        "max-size": "50m",
        "max-file": "5",
    }

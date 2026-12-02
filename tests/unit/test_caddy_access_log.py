"""Config-shape tests for Caddy's per-request access log.

The public site block logs every request as one JSON line on stdout, so slow
pages can be timed at the edge (`duration`). Credentials that ride in query
strings (signed storage URLs' `token`, Realtime's `apikey`) are redacted, and
the container's log is size-capped.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from tests.unit._caddyfile_helpers import block_after, site_block, strip_comments, text

REPO_ROOT = Path(__file__).resolve().parents[2]
PROD_COMPOSE = REPO_ROOT / "docker-compose.prod.yml"

REDACTED_QUERY_KEYS = ["token", "token_hash", "apikey", "access_token", "refresh_token", "code"]


def _log_block() -> str:
    site = site_block(strip_comments(text()))
    assert site is not None, "no {$CADDY_SITE_ADDRESSES} site block"
    log = block_after(site, r"(?m)^\s*log\b")
    assert log is not None, "site block has no `log { ... }` directive"
    return log


def _query_filter() -> str:
    query = block_after(_log_block(), r"request>uri\s+query\b")
    assert query is not None, "log has no `request>uri query { ... }` filter"
    return query


def test_site_block_logs_to_stdout():
    assert re.search(r"(?m)^\s*output\s+stdout\s*$", _log_block())


def test_log_is_json():
    log = _log_block()
    assert re.search(r"(?m)^\s*format\s+filter\b", log)
    assert re.search(r"(?m)^\s*wrap\s+json\s*$", log)


def test_credential_query_values_are_redacted():
    query = _query_filter()
    for key in REDACTED_QUERY_KEYS:
        assert re.search(rf"(?m)^\s*replace\s+{key}\s+REDACTED\s*$", query), key


def test_apikey_header_is_redacted():
    # Caddy already redacts Authorization and Cookie; Supabase's apikey header is ours to cover.
    assert re.search(r"(?m)^\s*request>headers>Apikey\s+replace\s+REDACTED\s*$", _log_block())


def test_tunnel_entrance_is_not_logged():
    tunnel = block_after(strip_comments(text()), r"(?m)^:8880\b")
    assert tunnel is not None
    assert not re.search(r"(?m)^\s*log\b", tunnel)


def test_caddy_container_log_is_capped():
    caddy = yaml.safe_load(PROD_COMPOSE.read_text(encoding="utf-8"))["services"]["caddy"]
    logging = caddy.get("logging") or {}
    assert logging.get("driver") == "json-file"
    assert logging.get("options", {}).get("max-size")
    assert logging.get("options", {}).get("max-file")

"""
Integration tests for genome variant sets' storage rules and privileges: which files a writer and
an admin may add or change, who may read sets, samples and files, who may run which function,
and running the migrations again or rolling them back.
"""

import pytest

from tests.integration.genome_browser_helpers import ready_build as ready_browser_build
from tests.integration.genome_reference_helpers import (
    OTHER_WRITER,
    WRITER,
    add_species,
    as_admin,
    as_role,
    new_genome_name,
    ready,
    refused,
)
from tests.integration.genome_variant_helpers import (
    BUCKET,
    ROLLBACKS,
    VARIANT_MIGRATIONS,
    add_samples,
    apply_migrations,
    put_files,
    ready_set,
    start_set,
)
from tests.integration.test_rnaseq_runs import _sql_body

psycopg = pytest.importorskip("psycopg")

WITHDRAW = "SELECT public.withdraw_genome_variant_set(%s, %s)"
WRITER_FUNCTIONS = (
    "start_genome_variant_set(bigint, text, jsonb, text, text, text, text, text)",
    "add_genome_variant_samples(bigint, jsonb)",
    "finish_genome_variant_set(bigint, jsonb, integer, bigint)",
    "abandon_genome_variant_set(bigint)",
)
# Called only by the set functions, the triggers or the table's check.
INTERNAL_FUNCTIONS = (
    "_own_variant_set(bigint)",
    "genome_variant_sets_number()",
    "genome_variant_sets_guard()",
    "genome_variant_samples_guard()",
    "genome_variant_files_ok(jsonb)",
)
READERS = ("bloom_user", "bloom_agent")


@pytest.fixture
def cur(pg_conn):
    with pg_conn.cursor() as c:
        apply_migrations(c)
        yield c
    pg_conn.rollback()


@pytest.fixture
def genome():
    return new_genome_name()


@pytest.fixture
def version_id(cur, genome):
    return ready(cur, genome, add_species(cur))[0]


def _insert_refused(cur, name, user=WRITER, role="bloom_writer"):
    as_role(cur, role, user)
    refused(cur, "INSERT INTO storage.objects (bucket_id, name, metadata) VALUES "
            "('genome-references', %s, '{\"size\": 1}')", (name,),
            psycopg.errors.InsufficientPrivilege)
    as_admin(cur)


def _count(cur, role, sql, params):
    as_role(cur, role, WRITER)
    cur.execute(sql, params)
    count = cur.fetchone()[0]
    as_admin(cur)
    return count


# --------------------------------------------------------------------------- #
# Storage
# --------------------------------------------------------------------------- #


def test_a_writer_adds_its_own_sets_pieces(cur, version_id):
    _, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    cur.execute("SELECT count(*) FROM storage.objects WHERE name LIKE %s", (f"{folder}/%",))
    assert cur.fetchone()[0] == 4


def test_another_writer_cannot_add_a_piece(cur, version_id):
    _, _, folder = start_set(cur, version_id)
    _insert_refused(cur, f"{folder}/variants.0001.vcf.gz", user=OTHER_WRITER)


def test_no_file_is_taken_outside_the_piece_names(cur, genome, version_id):
    _, _, folder = start_set(cur, version_id)
    for name in (f"{folder}/variants.vcf.gz", f"{folder}/variants.1.vcf.gz",
                 f"{folder}/variants.0001.vcf", f"{folder}/notes.txt",
                 f"{folder}/sub/variants.0001.vcf.gz",
                 f"{genome}/v1/variants/s9/variants.0001.vcf.gz"):
        _insert_refused(cur, name)


def test_the_pipeline_cannot_add_a_piece(cur, version_id):
    _, _, folder = start_set(cur, version_id)
    _insert_refused(cur, f"{folder}/variants.0001.vcf.gz", role="bloom_workflows")


@pytest.mark.parametrize("role", ["bloom_writer", "bloom_admin"])
def test_a_ready_sets_piece_cannot_be_added_again(cur, version_id, role):
    _, folder = ready_set(cur, version_id)
    cur.execute("SET LOCAL storage.allow_delete_query = 'true'")
    cur.execute("DELETE FROM storage.objects WHERE name = %s",
                (f"{folder}/variants.0002.vcf.gz.csi",))
    _insert_refused(cur, f"{folder}/variants.0002.vcf.gz.csi", role=role)


@pytest.mark.parametrize("role", ["bloom_writer", "bloom_admin"])
def test_a_ready_sets_folder_takes_no_new_file(cur, version_id, role):
    _, folder = ready_set(cur, version_id)
    _insert_refused(cur, f"{folder}/variants.0003.vcf.gz", role=role)


@pytest.mark.parametrize("command", ["UPDATE", "DELETE"])
@pytest.mark.parametrize("role", ["bloom_admin", "bloom_writer"])
@pytest.mark.parametrize("status", ["ready", "withdrawn"])
def test_a_finished_sets_files_cannot_be_changed(cur, version_id, command, role, status):
    set_id, folder = ready_set(cur, version_id)
    if status == "withdrawn":
        cur.execute(WITHDRAW, (set_id, "remade"))
    name = f"{folder}/variants.0001.vcf.gz"
    cur.execute("SET LOCAL storage.allow_delete_query = 'true'")
    as_role(cur, role, WRITER)
    cur.execute("SAVEPOINT no_effect")
    try:
        cur.execute(
            "UPDATE storage.objects SET metadata = '{\"size\": 2}' WHERE name = %s"
            if command == "UPDATE" else "DELETE FROM storage.objects WHERE name = %s", (name,),
        )
        assert cur.rowcount == 0
    except psycopg.errors.InsufficientPrivilege:
        pass
    finally:
        cur.execute("ROLLBACK TO SAVEPOINT no_effect")
        as_admin(cur)


@pytest.mark.parametrize("command", ["UPDATE", "DELETE"])
def test_admin_can_change_an_uploading_sets_files(cur, version_id, command):
    _, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    name = f"{folder}/variants.0001.vcf.gz.csi"
    cur.execute("SET LOCAL storage.allow_delete_query = 'true'")
    as_role(cur, "bloom_admin", WRITER)
    cur.execute(
        "UPDATE storage.objects SET metadata = '{\"size\": 2}' WHERE name = %s"
        if command == "UPDATE" else "DELETE FROM storage.objects WHERE name = %s", (name,),
    )
    assert cur.rowcount == 1
    as_admin(cur)


@pytest.mark.parametrize("role", READERS)
def test_the_set_files_can_be_read(cur, version_id, role):
    _, folder = ready_set(cur, version_id)
    assert _count(cur, role, "SELECT count(*) FROM storage.objects WHERE bucket_id = %s "
                  "AND name LIKE %s", (BUCKET, f"{folder}/%")) == 4


def test_browser_builds_still_upload(cur, version_id):
    ready_browser_build(cur, version_id)


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("role", READERS)
def test_readers_see_every_set(cur, version_id, role):
    start_set(cur, version_id)
    ready_set(cur, version_id)
    assert _count(cur, role, "SELECT count(*) FROM genome_variant_sets WHERE version_id = %s",
                  (version_id,)) == 2


@pytest.mark.parametrize("role", READERS)
def test_readers_see_samples_of_ready_sets_only(cur, version_id, role):
    uploading, _, _ = start_set(cur, version_id)
    add_samples(cur, uploading)
    ready_id, _ = ready_set(cur, version_id)
    withdrawn_id, _ = ready_set(cur, version_id)
    cur.execute(WITHDRAW, (withdrawn_id, "remade"))
    sql = "SELECT count(*) FROM genome_variant_samples WHERE variant_set_id = %s"
    assert [_count(cur, role, sql, (s,)) for s in (uploading, ready_id, withdrawn_id)] == [0, 2, 0]


@pytest.mark.parametrize("role", READERS)
def test_a_withdrawn_versions_samples_are_hidden(cur, version_id, role):
    set_id, _ = ready_set(cur, version_id)
    cur.execute("UPDATE public.genome_reference_versions SET status = 'withdrawn', "
                "withdrawn_reason = 'wrong assembly' WHERE id = %s", (version_id,))
    assert _count(cur, role, "SELECT count(*) FROM genome_variant_samples "
                  "WHERE variant_set_id = %s", (set_id,)) == 0


# --------------------------------------------------------------------------- #
# Privileges (asserted, never invoked as a denied role)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("table", ["genome_variant_sets", "genome_variant_samples"])
@pytest.mark.parametrize("role, privilege, allowed", [
    ("bloom_user", "SELECT", True), ("bloom_agent", "SELECT", True),
    ("bloom_writer", "SELECT", True), ("bloom_writer", "INSERT", False),
    ("bloom_user", "UPDATE", False), ("bloom_workflows", "SELECT", False),
    ("anon", "SELECT", False), ("authenticated", "SELECT", False),
    ("bloom_admin", "UPDATE", True),
])
def test_table_access(cur, table, role, privilege, allowed):
    cur.execute("SELECT has_table_privilege(%s, %s, %s)", (role, f"public.{table}", privilege))
    assert cur.fetchone()[0] is allowed


@pytest.mark.parametrize("function", WRITER_FUNCTIONS)
@pytest.mark.parametrize("role, allowed", [("bloom_writer", True), ("bloom_workflows", False),
                                           ("bloom_user", False), ("bloom_agent", False),
                                           ("bloom_admin", False), ("anon", False),
                                           ("authenticated", False)])
def test_who_may_make_a_set(cur, function, role, allowed):
    cur.execute("SELECT has_function_privilege(%s, %s, 'EXECUTE')",
                (role, f"public.{function}"))
    assert cur.fetchone()[0] is allowed


@pytest.mark.parametrize("role, allowed", [("bloom_admin", True), ("bloom_writer", False),
                                           ("bloom_user", False)])
def test_withdraw_is_admin_only(cur, role, allowed):
    cur.execute("SELECT has_function_privilege(%s, "
                "'public.withdraw_genome_variant_set(bigint, text)', 'EXECUTE')", (role,))
    assert cur.fetchone()[0] is allowed


@pytest.mark.parametrize("function", INTERNAL_FUNCTIONS)
@pytest.mark.parametrize("role", ["bloom_user", "bloom_agent", "bloom_writer", "bloom_workflows",
                                  "anon", "authenticated"])
def test_internal_functions_are_not_callable(cur, function, role):
    cur.execute("SELECT has_function_privilege(%s, %s, 'EXECUTE')", (role, f"public.{function}"))
    assert cur.fetchone()[0] is False


def test_only_writers_may_call_the_upload_check(cur):
    for role in ("bloom_user", "bloom_agent", "bloom_writer", "bloom_workflows", "bloom_admin",
                 "anon", "authenticated"):
        cur.execute("SELECT has_function_privilege(%s, 'public.may_upload_variant_file(text)', "
                    "'EXECUTE')", (role,))
        assert cur.fetchone()[0] is (role == "bloom_writer"), role


# --------------------------------------------------------------------------- #
# Running it again, and rolling it back
# --------------------------------------------------------------------------- #


def test_the_migration_can_be_run_again(cur, genome, version_id):
    set_id, _ = ready_set(cur, version_id)
    for migration in VARIANT_MIGRATIONS:
        cur.execute(_sql_body(migration))
    cur.execute("SELECT status FROM genome_variant_sets WHERE id = %s", (set_id,))
    assert cur.fetchone()[0] == "ready"
    assert start_set(cur, version_id)[2] == f"{genome}/v1/variants/s2"


def test_the_rollback_leaves_browser_builds_working(cur, version_id):
    ready_set(cur, version_id)
    for rollback in ROLLBACKS:
        cur.execute(_sql_body(rollback))
    cur.execute("SELECT to_regclass('public.genome_variant_sets') IS NULL, "
                "to_regclass('public.genome_variant_samples') IS NULL")
    assert cur.fetchone() == (True, True)
    ready_browser_build(cur, version_id)

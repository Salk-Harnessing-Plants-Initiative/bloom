"""
Integration tests for genome variant sets: numbering and folders, what a set records, finishing
against the stored files, samples and their accessions, and the write-once rules. Storage rules
and who may do what are in test_genome_variant_access.py.
"""

import json

import pytest

from tests.integration.genome_reference_helpers import (
    OTHER_WRITER,
    WRITER,
    add_species,
    as_admin,
    as_role,
    new_genome_name,
    ready,
    refused,
    start,
)
from tests.integration.genome_variant_helpers import (
    CLI,
    FILES,
    FILTERS,
    SAMPLES,
    SHA,
    VARIANTS,
    add_accession,
    add_samples,
    apply_migrations,
    entry,
    files_json,
    finish_set,
    new_set_name,
    put_files,
    ready_set,
    start_set,
)

psycopg = pytest.importorskip("psycopg")

FINISH = "SELECT public.finish_genome_variant_set(%s, %s, %s, %s)"
ADD = "SELECT public.add_genome_variant_samples(%s, %s)"
ABANDON = "SELECT public.abandon_genome_variant_set(%s)"
WITHDRAW = "SELECT public.withdraw_genome_variant_set(%s, %s)"
NOT_NOW = psycopg.errors.ObjectNotInPrerequisiteState
BAD = psycopg.errors.InvalidParameterValue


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


def _set(cur, set_id):
    cur.execute("SELECT status, files, sample_count, variant_count, ready_at IS NOT NULL "
                "FROM genome_variant_sets WHERE id = %s", (set_id,))
    return cur.fetchone()


def _samples(cur, set_id):
    cur.execute("SELECT sample_name, accession_id FROM genome_variant_samples "
                "WHERE variant_set_id = %s ORDER BY sample_name", (set_id,))
    return cur.fetchall()


def _refused_as_writer(cur, sql, params, error, match=None, user=WRITER):
    as_role(cur, "bloom_writer", user)
    refused(cur, sql, params, error, match=match)
    as_admin(cur)


# --------------------------------------------------------------------------- #
# Starting
# --------------------------------------------------------------------------- #


def test_sets_are_numbered_per_version_with_their_folder(cur, genome, version_id):
    set_id, number, folder = start_set(cur, version_id)
    assert (number, folder) == (1, f"{genome}/v1/variants/s1")
    assert _set(cur, set_id) == ("uploading", None, None, None, False)
    assert start_set(cur, version_id)[1:] == (2, f"{genome}/v1/variants/s2")


def test_a_set_records_its_source_filters_and_cli_version(cur, version_id):
    set_id, _, _ = start_set(
        cur, version_id, name="Sorghum diversity panel",
        p_description="2,144 lines", p_citation="Boatwright et al. 2022",
        p_doi="10.1111/tpj.15853", p_source_url="https://example.org/sorghum",
    )
    cur.execute("SELECT name, description, citation, doi, source_url, filters, cli_version "
                "FROM genome_variant_sets WHERE id = %s", (set_id,))
    assert cur.fetchone() == ("Sorghum diversity panel", "2,144 lines", "Boatwright et al. 2022",
                              "10.1111/tpj.15853", "https://example.org/sorghum", FILTERS, CLI)


def test_the_source_is_optional(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    cur.execute("SELECT citation, doi, source_url FROM genome_variant_sets WHERE id = %s",
                (set_id,))
    assert cur.fetchone() == (None, None, None)


def test_a_live_name_is_used_once_per_version(cur, version_id):
    start_set(cur, version_id, name="RSA panel")
    as_role(cur, "bloom_writer", OTHER_WRITER)
    refused(cur, "SELECT * FROM public.start_genome_variant_set(%s, %s, %s, %s)",
            (version_id, "rsa PANEL", json.dumps(FILTERS), CLI), NOT_NOW,
            match="already has a variant set named")
    as_admin(cur)


def test_an_abandoned_sets_name_can_be_used_again(cur, version_id):
    set_id, _, _ = start_set(cur, version_id, name="RSA panel")
    as_role(cur, "bloom_writer", WRITER)
    cur.execute(ABANDON, (set_id,))
    as_admin(cur)
    assert start_set(cur, version_id, name="RSA panel")[1] == 2


def test_the_same_name_on_another_version_is_fine(cur, version_id):
    start_set(cur, version_id, name="RSA panel")
    other = ready(cur, new_genome_name(), add_species(cur))[0]
    assert start_set(cur, other, name="RSA panel")[1] == 1


@pytest.mark.parametrize("field, value", [
    ("p_name", "  "), ("p_name", "x" * 201), ("p_description", "x" * 2001),
    ("p_citation", "x" * 2001), ("p_doi", "doi:10.1/x"), ("p_doi", "10.1111/ space"),
    ("p_source_url", "ftp://example.org"), ("p_source_url", "https://a b"),
    ("p_cli_version", ""), ("p_cli_version", "0.1 beta"), ("p_filters", "[]"),
    ("p_filters", json.dumps({"note": "x" * 2001})),
])
def test_bad_set_details_are_refused(cur, version_id, field, value):
    as_role(cur, "bloom_writer", WRITER)
    args = {"p_version_id": version_id, "p_name": new_set_name(),
            "p_filters": json.dumps(FILTERS), "p_cli_version": CLI, field: value}
    refused(cur, "SELECT * FROM public.start_genome_variant_set("
            + ", ".join(f"{k} => %({k})s" for k in args) + ")", args,
            (BAD, psycopg.errors.CheckViolation))
    as_admin(cur)


@pytest.mark.parametrize("state", ["uploading", "withdrawn"])
def test_a_version_that_is_not_ready_is_refused(cur, genome, state):
    species = add_species(cur)
    if state == "uploading":
        version_id = start(cur, genome, species=species)[0]
    else:
        version_id = ready(cur, genome, species)[0]
        cur.execute("UPDATE public.genome_reference_versions SET status = 'withdrawn', "
                    "withdrawn_reason = 'wrong assembly' WHERE id = %s", (version_id,))
    as_role(cur, "bloom_writer", WRITER)
    refused(cur, "SELECT * FROM public.start_genome_variant_set(%s, 'p', '{}', '0.1')",
            (version_id,), NOT_NOW, match="not ready")
    as_admin(cur)


def test_an_unknown_version_is_refused(cur):
    as_role(cur, "bloom_writer", WRITER)
    refused(cur, "SELECT * FROM public.start_genome_variant_set(%s, 'p', '{}', '0.1')",
            (2 ** 40,), psycopg.errors.ForeignKeyViolation, match="no genome version")
    as_admin(cur)


# --------------------------------------------------------------------------- #
# Samples
# --------------------------------------------------------------------------- #


def test_samples_are_kept_with_their_accessions(cur, version_id):
    accession_id, accession = add_accession(cur)
    set_id, _, _ = start_set(cur, version_id)
    added = add_samples(cur, set_id, [{"sample_name": "S1", "accession": accession},
                                      {"sample_name": "S2", "accession": None}])
    assert added == 2
    assert _samples(cur, set_id) == [("S1", accession_id), ("S2", None)]


def test_sending_a_batch_again_adds_nothing(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    add_samples(cur, set_id)
    assert add_samples(cur, set_id) == 0


def test_an_unknown_accession_is_refused(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    _refused_as_writer(cur, ADD, (set_id, json.dumps([{"sample_name": "S1",
                                                       "accession": "no-such-line"}])),
                       BAD, match="no accession named no-such-line")


def test_a_sample_added_again_with_another_accession_is_refused(cur, version_id):
    _, accession = add_accession(cur)
    set_id, _, _ = start_set(cur, version_id)
    add_samples(cur, set_id, [{"sample_name": "S1", "accession": None}])
    _refused_as_writer(cur, ADD, (set_id, json.dumps([{"sample_name": "S1",
                                                       "accession": accession}])),
                       psycopg.errors.UniqueViolation, match="different accession")


@pytest.mark.parametrize("samples, match", [
    ([], "1 to 5000"),
    ([{"sample_name": f"S{i}", "accession": None} for i in range(5001)], "1 to 5000"),
    ({"sample_name": "S1"}, "1 to 5000"),
    ([{"sample_name": "S1", "accession": None}] * 2, "more than once"),
])
def test_a_bad_batch_is_refused(cur, version_id, samples, match):
    set_id, _, _ = start_set(cur, version_id)
    _refused_as_writer(cur, ADD, (set_id, json.dumps(samples)), BAD, match=match)


@pytest.mark.parametrize("name", ["", "   ", "x" * 201, None])
def test_a_bad_sample_name_is_refused(cur, version_id, name):
    set_id, _, _ = start_set(cur, version_id)
    _refused_as_writer(cur, ADD, (set_id, json.dumps([{"sample_name": name, "accession": None}])),
                       (psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation))


def test_another_writer_cannot_add_samples(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    _refused_as_writer(cur, ADD, (set_id, json.dumps(list(SAMPLES))),
                       psycopg.errors.InsufficientPrivilege, match="someone else",
                       user=OTHER_WRITER)


def test_a_ready_sets_samples_never_change(cur, version_id):
    set_id, _ = ready_set(cur, version_id)
    _refused_as_writer(cur, ADD, (set_id, json.dumps([{"sample_name": "S9", "accession": None}])),
                       NOT_NOW, match="is ready, not uploading")
    for sql in ("UPDATE genome_variant_samples SET sample_name = 'x' WHERE variant_set_id = %s",
                "DELETE FROM genome_variant_samples WHERE variant_set_id = %s"):
        refused(cur, sql, (set_id,), NOT_NOW, match="its samples cannot change")


def test_an_accession_in_a_set_cannot_be_deleted(cur, version_id):
    accession_id, accession = add_accession(cur)
    set_id, _, _ = start_set(cur, version_id)
    add_samples(cur, set_id, [{"sample_name": "S1", "accession": accession}])
    refused(cur, "DELETE FROM accessions WHERE id = %s", (accession_id,),
            psycopg.errors.ForeignKeyViolation)


# --------------------------------------------------------------------------- #
# Finishing
# --------------------------------------------------------------------------- #


def test_finish_records_the_files_and_counts(cur, version_id):
    set_id, _ = ready_set(cur, version_id)
    status, files, samples, variants, has_ready_at = _set(cur, set_id)
    assert (status, samples, variants, has_ready_at) == ("ready", 2, VARIANTS, True)
    assert files == {name: entry(name, size) for name, size in FILES.items()}


def test_one_piece_is_enough(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    one = {"variants.0001.vcf.gz", "variants.0001.vcf.gz.csi"}
    put_files(cur, folder, only=one)
    add_samples(cur, set_id)
    finish_set(cur, set_id, files=files_json({"variants.0002.vcf.gz": None,
                                              "variants.0002.vcf.gz.csi": None}))
    assert _set(cur, set_id)[0] == "ready"


def test_finish_without_a_file_is_refused(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder, only=set(FILES) - {"variants.0002.vcf.gz.csi"})
    add_samples(cur, set_id)
    _refused_as_writer(cur, FINISH, (set_id, files_json(), 2, VARIANTS), BAD,
                       match="variants.0002.vcf.gz.csi has not been uploaded")


def test_finish_against_a_different_size_is_refused(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    files = files_json({"variants.0001.vcf.gz.csi": {"sha256": SHA, "bytes": 129}})
    _refused_as_writer(cur, FINISH, (set_id, files, 2, VARIANTS), BAD,
                       match="is 128 bytes in storage, not 129")


def test_finish_with_a_file_left_out_of_the_record_is_refused(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    files = files_json({"variants.0002.vcf.gz": None, "variants.0002.vcf.gz.csi": None})
    _refused_as_writer(cur, FINISH, (set_id, files, 2, VARIANTS), BAD,
                       match="variants.0002.vcf.gz is stored but not recorded")


def test_finish_with_the_wrong_sample_count_is_refused(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    _refused_as_writer(cur, FINISH, (set_id, files_json(), 3, VARIANTS), BAD,
                       match="holds 2 samples, not 3")


@pytest.mark.parametrize("variants", [0, -1, None])
def test_finish_needs_variants(cur, version_id, variants):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    _refused_as_writer(cur, FINISH, (set_id, files_json(), 2, variants), BAD,
                       match="at least one variant")


@pytest.mark.parametrize("files", [
    json.dumps({}),
    json.dumps(["variants.0001.vcf.gz"]),
    files_json({"variants.0002.vcf.gz.csi": None}),
    files_json({"variants.0001.vcf.gz": None}),
    files_json({"variants.0003.vcf.gz": entry("variants.0003.vcf.gz", 1),
                "variants.0003.vcf.gz.csi": entry("variants.0003.vcf.gz.csi", 1),
                "variants.0002.vcf.gz": None, "variants.0002.vcf.gz.csi": None}),
    files_json({"variants.1.vcf.gz": entry("variants.1.vcf.gz", 1)}),
    files_json({"notes.txt": {"sha256": SHA, "bytes": 1}}),
    files_json({"variants.0001.vcf.gz": {**entry("variants.0001.vcf.gz", 4096),
                                         "sha256": "E" * 64}}),
    files_json({"variants.0001.vcf.gz": entry("variants.0001.vcf.gz", 0)}),
    files_json({"variants.0001.vcf.gz": entry("variants.0001.vcf.gz", "4096")}),
    files_json({"variants.0001.vcf.gz": {**entry("variants.0001.vcf.gz", 4096), "note": "x"}}),
    files_json({"variants.0001.vcf.gz": {"bytes": 4096, "contigs": ["Chr1"]}}),
    files_json({"variants.0001.vcf.gz": {"sha256": SHA, "bytes": 4096}}),
    files_json({"variants.0001.vcf.gz": entry("variants.0001.vcf.gz", 4096, contigs=())}),
    files_json({"variants.0001.vcf.gz": entry("variants.0001.vcf.gz", 4096, contigs=[1])}),
    files_json({"variants.0001.vcf.gz": entry("variants.0001.vcf.gz", 4096,
                                              contigs=["Chr 1"])}),
    files_json({"variants.0001.vcf.gz.csi": {"sha256": SHA, "bytes": 128,
                                             "contigs": ["Chr1"]}}),
])
def test_finish_with_a_bad_file_record_is_refused(cur, version_id, files):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    _refused_as_writer(cur, FINISH, (set_id, files, 2, VARIANTS), BAD,
                       match="each VCF piece and its .csi")


def test_a_set_of_a_version_withdrawn_meanwhile_cannot_finish(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    cur.execute("UPDATE public.genome_reference_versions SET status = 'withdrawn', "
                "withdrawn_reason = 'wrong assembly' WHERE id = %s", (version_id,))
    _refused_as_writer(cur, FINISH, (set_id, files_json(), 2, VARIANTS), NOT_NOW,
                       match="cannot be made ready")


def test_another_writer_cannot_finish(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    _refused_as_writer(cur, FINISH, (set_id, files_json(), 2, VARIANTS),
                       psycopg.errors.InsufficientPrivilege, match="someone else",
                       user=OTHER_WRITER)


def test_a_set_finishes_once(cur, version_id):
    set_id, _ = ready_set(cur, version_id)
    _refused_as_writer(cur, FINISH, (set_id, files_json(), 2, VARIANTS), NOT_NOW,
                       match="is ready, not uploading")


# --------------------------------------------------------------------------- #
# Abandoning, withdrawing, write-once
# --------------------------------------------------------------------------- #


def test_abandon_removes_the_samples_and_keeps_the_number(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    add_samples(cur, set_id)
    as_role(cur, "bloom_writer", WRITER)
    cur.execute(ABANDON, (set_id,))
    assert cur.fetchone()[0] is True
    cur.execute(ABANDON, (set_id,))
    assert cur.fetchone()[0] is False
    as_admin(cur)
    assert _set(cur, set_id)[0] == "abandoned"
    assert _samples(cur, set_id) == []
    assert start_set(cur, version_id)[1] == 2


def test_a_ready_set_cannot_be_abandoned(cur, version_id):
    set_id, _ = ready_set(cur, version_id)
    _refused_as_writer(cur, ABANDON, (set_id,), NOT_NOW, match="is ready, not uploading")


def test_another_writer_cannot_abandon(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    _refused_as_writer(cur, ABANDON, (set_id,), psycopg.errors.InsufficientPrivilege,
                       match="someone else", user=OTHER_WRITER)


def test_withdraw_records_when_and_why(cur, version_id):
    set_id, _ = ready_set(cur, version_id, name="RSA panel")
    cur.execute(WITHDRAW, (set_id, "wrong assembly"))
    cur.execute("SELECT status, withdrawn_reason, withdrawn_at IS NOT NULL "
                "FROM genome_variant_sets WHERE id = %s", (set_id,))
    assert cur.fetchone() == ("withdrawn", "wrong assembly", True)
    # Its name is free again.
    assert start_set(cur, version_id, name="RSA panel")[1] == 2


@pytest.mark.parametrize("reason", ["  ", None, "x" * 1001])
def test_withdraw_needs_a_reason(cur, version_id, reason):
    set_id, _ = ready_set(cur, version_id)
    refused(cur, WITHDRAW, (set_id, reason), psycopg.errors.CheckViolation)


def test_an_admin_can_add_the_source_later(cur, version_id):
    set_id, _ = ready_set(cur, version_id)
    cur.execute("UPDATE genome_variant_sets SET citation = 'Smith 2027', doi = '10.1234/abc', "
                "source_url = 'https://doi.org/10.1234/abc' WHERE id = %s", (set_id,))
    cur.execute("SELECT citation, doi FROM genome_variant_sets WHERE id = %s", (set_id,))
    assert cur.fetchone() == ("Smith 2027", "10.1234/abc")


# Each is refused by the guard itself, not by a check the table would apply anyway.
@pytest.mark.parametrize("assignment", [
    "files = '{}'", "sample_count = 9", "variant_count = 9",
    "ready_at = ready_at - interval '1 day'", "folder = 'x'", "name = 'other'",
    "description = 'other'", "filters = '{}'", "cli_version = '9.9'", "set_number = 7",
    "status = 'uploading'", "status = 'abandoned'",
])
@pytest.mark.parametrize("status", ["ready", "withdrawn"])
def test_a_finished_set_never_changes(cur, version_id, status, assignment):
    set_id, _ = ready_set(cur, version_id)
    if status == "withdrawn":
        cur.execute(WITHDRAW, (set_id, "remade"))
    refused(cur, f"UPDATE genome_variant_sets SET {assignment} WHERE id = %s", (set_id,),
            NOT_NOW)


@pytest.mark.parametrize("assignment", [
    "status = 'ready'", "withdrawn_reason = 'other'", "withdrawn_at = now() - interval '1 day'",
])
def test_a_withdrawal_is_final(cur, version_id, assignment):
    set_id, _ = ready_set(cur, version_id)
    cur.execute(WITHDRAW, (set_id, "remade"))
    refused(cur, f"UPDATE genome_variant_sets SET {assignment} WHERE id = %s", (set_id,),
            NOT_NOW)


@pytest.mark.parametrize("status", ["uploading", "abandoned", "ready", "withdrawn"])
def test_no_set_is_deleted(cur, version_id, status):
    if status in ("uploading", "abandoned"):
        set_id = start_set(cur, version_id)[0]
        if status == "abandoned":
            as_role(cur, "bloom_writer", WRITER)
            cur.execute(ABANDON, (set_id,))
            as_admin(cur)
    else:
        set_id, _ = ready_set(cur, version_id)
        if status == "withdrawn":
            cur.execute(WITHDRAW, (set_id, "remade"))
    refused(cur, "DELETE FROM genome_variant_sets WHERE id = %s", (set_id,), NOT_NOW,
            match="instead of deleting it")


def test_admin_cannot_make_a_set_ready_without_its_samples(cur, version_id):
    set_id, _, folder = start_set(cur, version_id)
    put_files(cur, folder)
    add_samples(cur, set_id)
    refused(cur, "UPDATE genome_variant_sets SET status = 'ready', files = %s, sample_count = 9, "
            "variant_count = 1, ready_at = now() WHERE id = %s", (files_json(), set_id), BAD,
            match="holds 2 samples, not 9")


def test_admin_cannot_abandon_a_set_that_still_holds_samples(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    add_samples(cur, set_id)
    refused(cur, "UPDATE genome_variant_sets SET status = 'abandoned' WHERE id = %s",
            (set_id,), NOT_NOW, match="still holds samples")


def test_an_uploading_set_cannot_jump_to_withdrawn(cur, version_id):
    set_id, _, _ = start_set(cur, version_id)
    refused(cur, "UPDATE genome_variant_sets SET status = 'withdrawn', "
            "withdrawn_reason = 'no' WHERE id = %s", (set_id,), NOT_NOW,
            match="cannot go from uploading")

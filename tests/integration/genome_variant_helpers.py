"""Shared helpers for the genome variant set tests.

Each test applies the genome, annotation, browser and variant migrations inside its own
transaction and rolls it back, so the database is left unchanged whatever it already holds.
Files are stood in for by storage.objects rows with a size.
"""

import json
import uuid

import pytest

from tests.integration.annotation_enrichment_helpers import call, put_file
from tests.integration.genome_browser_helpers import (
    apply_migrations as apply_browser_migrations,
)
from tests.integration.genome_reference_helpers import WRITER
from tests.integration.test_rnaseq_runs import _find_one, _sql_body

psycopg = pytest.importorskip("psycopg")

VARIANT_MIGRATIONS = tuple(
    _find_one("migrations", f"*_{name}.sql")
    for name in ("add_genome_variants", "add_genome_variant_uploads")
)
# Run in this order.
ROLLBACKS = tuple(
    _find_one("rollbacks", f"*_{name}_rollback.sql")
    for name in ("add_genome_variant_uploads", "add_genome_variants")
)
BUCKET = "genome-references"
SHA = "d" * 64
CLI = "0.14.0"
FILTERS = {"pass_only": True, "min_maf": 0.05, "max_missing": 0.2, "samples": "all"}
# Two pieces, each a VCF and its index, and the size the tests store each at.
FILES = {
    "variants.0001.vcf.gz": 4096,
    "variants.0001.vcf.gz.csi": 128,
    "variants.0002.vcf.gz": 2048,
    "variants.0002.vcf.gz.csi": 96,
}
SAMPLES = (
    {"sample_name": "PI_548362", "accession": None},
    {"sample_name": "11:ISLA", "accession": None},
)
VARIANTS = 322300


def apply_migrations(c) -> None:
    """The genome, annotation and browser migrations, then the variant migrations."""
    c.execute("DROP TABLE IF EXISTS public.genome_variant_samples CASCADE")
    c.execute("DROP TABLE IF EXISTS public.genome_variant_sets CASCADE")
    apply_browser_migrations(c)
    for migration in VARIANT_MIGRATIONS:
        c.execute(_sql_body(migration))


def new_set_name() -> str:
    return f"panel-{uuid.uuid4().hex[:8]}"


def start_set(cur, version_id, name=None, user=WRITER, role="bloom_writer", **extra):
    """Start a set: (set id, number, folder)."""
    args = {"p_version_id": version_id, "p_name": name or new_set_name(),
            "p_filters": json.dumps(FILTERS), "p_cli_version": CLI, **extra}
    return call(cur, "SELECT * FROM public.start_genome_variant_set("
                + ", ".join(f"{k} => %({k})s" for k in args) + ")", args, user=user, role=role)


def put_files(cur, folder, only=None, user=WRITER, role="bloom_writer") -> None:
    """Store the set's files, or only the basenames named, as Storage records an upload."""
    for basename, size in FILES.items():
        if only is None or basename in only:
            put_file(cur, BUCKET, f"{folder}/{basename}", size=size, user=user, role=role)


def entry(name: str, size: int, contigs=("Chr1",)) -> dict:
    """A file's record: a piece also names the contigs it holds."""
    if name.endswith(".csi"):
        return {"sha256": SHA, "bytes": size}
    return {"sha256": SHA, "bytes": size, "contigs": list(contigs)}


def files_json(overrides=None) -> str:
    """Every file with its checksum and size, as finish takes them.

    `overrides` maps a basename to its entry; `None` leaves that file out.
    """
    files = {name: entry(name, size) for name, size in FILES.items()}
    files.update(overrides or {})
    return json.dumps({name: entry for name, entry in files.items() if entry is not None})


def add_samples(cur, set_id, samples=SAMPLES, user=WRITER, role="bloom_writer"):
    """Add samples to a set; returns how many were new."""
    return call(cur, "SELECT public.add_genome_variant_samples(%s, %s)",
                (set_id, json.dumps(list(samples))), user=user, role=role)[0]


def finish_set(cur, set_id, files=None, sample_count=len(SAMPLES), variant_count=VARIANTS,
               user=WRITER, role="bloom_writer"):
    return call(cur, "SELECT public.finish_genome_variant_set(%s, %s, %s, %s)",
                (set_id, files_json() if files is None else files, sample_count, variant_count),
                user=user, role=role)


def ready_set(cur, version_id, name=None):
    """A ready set with its files stored and SAMPLES added: (set id, folder)."""
    set_id, _, folder = start_set(cur, version_id, name=name)
    put_files(cur, folder)
    add_samples(cur, set_id)
    finish_set(cur, set_id)
    return set_id, folder


def add_accession(cur, name=None) -> tuple[int, str]:
    name = name or f"acc-{uuid.uuid4().hex[:10]}"
    cur.execute("INSERT INTO public.accessions (name) VALUES (%s) RETURNING id", (name,))
    return cur.fetchone()[0], name

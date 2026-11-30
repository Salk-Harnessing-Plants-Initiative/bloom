"""`bloomctl scrna de load`: add a differential expression result to a loaded dataset.

The result is a `rank_genes_groups` block in the uns of the file the dataset was loaded from
(checked by fingerprint), so its clusters, genotypes and genes are the stored ones. Each call
loads one block as one DE run; a stopped load continues when the same command runs again.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import click

from ..credentials import DEFAULT_PROFILE
from . import _cells, _de, _de_shapes, _object, _session, _writer
from ._text import listed, visible

NOT_WRITTEN = "Nothing was written."
# The pipeline's account may add DE only while it is loading a dataset, and this needs it loaded.
DE_LOAD_ROLES = ("bloom_writer", "bloom_admin")


@click.group(name="de")
def de() -> None:
    """A dataset's differential expression."""


@de.command(name="load")
@click.argument("dataset")
@click.argument("file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--key", required=True, metavar="KEY",
              help="The uns key holding the result (scanpy's rank_genes_groups layout).")
@click.option("--genotypes", nargs=2, metavar="GROUP1 GROUP2",
              help="For a result comparing two genotypes within each cell type: which two, "
                   "GROUP1 being the one a positive fold change is higher in.")
@click.option("-p", "--profile", default=DEFAULT_PROFILE, show_default=True,
              help="Credentials profile to use.")
@click.option("-y", "--yes", is_flag=True,
              help="Go ahead without asking; needed when there is no terminal (scripts, CI).")
@click.option("--dry-run", is_flag=True,
              help="Run every check and show what would be written, then stop.")
def load(dataset: str, file: Path, key: str, genotypes: tuple[str, str] | None,
         profile: str, yes: bool, dry_run: bool) -> None:
    """Load uns[KEY] of FILE into DATASET (its id or name) as one DE run.

    The result is read by its shape: each cell type against the rest, each against one cell
    type, or, with --genotypes, two genotypes within each cell type. FILE must be the file
    DATASET was loaded from. Needs a writer or admin login.
    """
    if not dry_run and not yes and not _interactive():
        raise click.ClickException(
            f"there is no terminal to ask for confirmation in. Pass --yes to go ahead, or "
            f"--dry-run to run the checks. {NOT_WRITTEN}")
    conn = _session.connect(profile)
    if conn.role not in DE_LOAD_ROLES:
        raise click.ClickException(
            f"this login signs in as {conn.role or 'no role'}; adding DE to a loaded dataset "
            f"needs bloom_writer or bloom_admin. {NOT_WRITTEN}")
    writer = _writer.Writer(conn.client, lambda: _session.connect(profile).client,
                            _marker(dataset))
    found = _refused(lambda: _dataset(writer, dataset))
    writer.marker = _marker(found["name"])  # by name, as the upload's, however DATASET was typed
    options = _refused(lambda: _load_options(found))
    _refused(writer.marker.check)
    _refused(lambda: _same_file(found, file))
    cells, result = _refused(lambda: _result(writer, found, file, key, genotypes, options))
    name = visible((found.get("name") or "").strip())
    click.echo(f"Dataset {found['id']} ({name}): {_de.describe(result)}", err=True)
    if genotypes:
        for genotype, part in zip(genotypes, ("group", "reference")):
            click.echo(f"  {visible(genotype)}: {visible(str(result.params[part]))}", err=True)
    if dry_run:
        click.echo(f"Dry run — every check passed. {NOT_WRITTEN}")
        raise click.exceptions.Exit(0)
    if not yes and not click.confirm(f"Load uns[{key!r}] into dataset {found['id']}?",
                                     default=False, err=True):
        click.echo(NOT_WRITTEN, err=True)
        raise click.exceptions.Exit(1)
    started = _started_run(writer, found["id"], result)
    try:
        _de.write(writer, found["id"], result, cells)
    except _writer.LoadError as exc:
        raise click.ClickException(f"loading stopped: {visible(str(exc))}") from exc
    except KeyboardInterrupt:
        raise click.ClickException(
            "interrupted. A write may still be finishing on the server, so wait "
            f"{writer.marker.wait_text()}, then run the same command again to continue"
        ) from None
    run_id = _started_run(writer, found["id"], result)
    if started:
        click.echo(f"DE run {run_id} was already started from uns[{key!r}]; anything it was "
                   "missing has been added")
    else:
        n = len(result.comparisons)
        click.echo(f"Loaded uns[{key!r}] into dataset {found['id']} as DE run {run_id}: "
                   f"{n} comparison{'' if n == 1 else 's'}, {result.n_genes:,} gene results")


def _interactive() -> bool:
    return sys.stdin.isatty()


def _marker(name: str) -> _writer.Marker:
    return _writer.Marker(_writer.marker_path(_object.staging_dir(), name))


def _refused(call):
    """Run a check that may refuse; a refusal here comes before anything is written."""
    try:
        return call()
    except _writer.LoadError as exc:
        raise click.ClickException(f"{visible(str(exc))}. {NOT_WRITTEN}") from exc


def _dataset(writer: _writer.Writer, dataset: str) -> dict:
    """The live, loaded dataset with this id, or this name."""
    by_id = dataset.strip().isdigit()
    filters = [("is_", "deleted_at", "null")]
    if by_id:
        filters.append(("eq", "id", int(dataset)))
    rows = _writer.read_all(writer, "scrna_datasets", _writer.DATASET_COLUMNS, filters=filters)
    found = rows[0] if by_id and rows else (None if by_id else
                                            _writer.pick_dataset(rows, dataset))
    if found is None:
        raise _writer.LoadError(f"no dataset {visible(dataset)} in Bloom")
    if not found.get("ingested_at"):
        raise _writer.LoadError(
            f"dataset {found['id']} hasn't finished loading; finish it with `bloomctl scrna "
            "hdf5 upload` first")
    return found


def _load_options(found: dict) -> dict[str, Any]:
    options = (found.get("metadata") or {}).get("load_options") or {}
    if not options.get("annotation"):
        raise _writer.LoadError(
            f"dataset {found['id']} records no cell-type column (it wasn't loaded by "
            "`bloomctl scrna hdf5 upload`), so its results can't be matched to its cells")
    return options


def _same_file(found: dict, file: Path) -> None:
    stored, this = found.get("source_checksum"), _object.fingerprint_of(file)
    if stored != this:
        raise _writer.LoadError(
            f"{visible(file.name)} isn't the file dataset {found['id']} was loaded from: its "
            f"SHA-256 is {this}, the dataset's is {stored or 'not recorded'}")


def _result(writer: _writer.Writer, found: dict, file: Path, key: str,
            genotypes: tuple[str, str] | None, options: dict) -> tuple[dict, _de.Result]:
    """The dataset's cells as the file holds them, and the result read from uns[key]."""
    cells = _cells.read_cells(
        file, options["annotation"], options.get("sample_column") or "sample",
        options.get("umap_key") or "X_umap", None, options.get("source_column"),
        options.get("genotype_column"), tuple(options.get("facets") or ()))
    if genotypes:
        _recorded_genotypes(writer, found["id"], genotypes)
    stored, symbols = _de.stored_block(file, key)
    result = _de_shapes.from_block(stored, key, options["annotation"], cells, genotypes,
                                   symbols)
    _de.checked_genes(writer, found["id"], result)
    return cells, result


def _recorded_genotypes(writer: _writer.Writer, dataset_id: int,
                        genotypes: tuple[str, str]) -> None:
    names = sorted(r["name"] for r in _writer.read_all(
        writer, "scrna_genotypes", "name", filters=[("eq", "dataset_id", dataset_id)]))
    absent = [g for g in genotypes if g not in names]
    if absent:
        raise _writer.LoadError(
            f"--genotypes names {listed(map(repr, absent))}, which dataset {dataset_id} doesn't "
            f"record; its genotypes are {listed(names) or 'none'}")


def _started_run(writer: _writer.Writer, dataset_id: int, result: _de.Result) -> int | None:
    rows = _writer.read_all(writer, "scrna_de_runs", "id", filters=[
        ("eq", "dataset_id", dataset_id), ("eq", "params_hash", result.params_hash)])
    return rows[0]["id"] if rows else None

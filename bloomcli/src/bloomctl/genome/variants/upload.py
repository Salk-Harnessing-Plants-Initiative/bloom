"""`bloomctl genome variants upload`: load a population VCF into Bloom as a variant set.

The genome version's sequence is downloaded from its browser build and checked against Bloom's
record; every VCF is then read once, checked against it, filtered and written as indexed pieces
(see _vcf). Only when all of that works is a set started; the pieces are uploaded, the samples
sent in batches with their accessions, and the set finished. With --dry-run nothing is started:
the command reports what would be stored. A stop signal anywhere removes the temporary files; a
failure or a stop after the start also abandons the set.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import click

from ... import __version__
from ..._signals import stop_signals_interrupt
from ...credentials import DEFAULT_PROFILE
from ...exits import InProgress, Transient
from ...scrna import _session, _transfer
from ...scrna._text import visible
from .. import _files
from .._index import require_htslib
from ..download import NAMED, Unavailable, ready_version
from ..index import _rpc
from ..upload import WRITER_ROLE, send
from . import _reference, _samples, _vcf

CONTENT_TYPES = {".gz": "application/gzip", ".csi": "application/octet-stream"}
# A batch of samples is sent again this many times after a server error; sending again is safe.
SAMPLE_SEND_TRIES = 3


@click.command(name="upload")
@click.argument("genome")
@click.argument("vcfs", nargs=-1, required=True,
                type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--name", required=True, help="The set's name, unique among the version's sets.")
@click.option("--description", help="What the set is, e.g. the panel and how it was called.")
@click.option("--citation", help="The paper or dataset the genotypes come from.")
@click.option("--doi", help="Its DOI, e.g. 10.1111/tpj.15853.")
@click.option("--source-url", help="Where the VCF was published.")
@click.option("--accessions", "accessions", type=click.Path(exists=True, dir_okay=False,
              path_type=Path),
              help="TSV with header sample<TAB>accession: the Bloom accession each sample is.")
@click.option("--keep-samples", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="File with one sample name per line: keep only these samples.")
@click.option("--min-maf", type=click.FloatRange(0, 0.5), default=0.05, show_default=True,
              help="Keep sites whose minor allele is at least this share of called alleles.")
@click.option("--max-missing", type=click.FloatRange(0, 1), default=0.2, show_default=True,
              help="Keep sites with at most this share of allele copies uncalled.")
@click.option("--all-sites", is_flag=True,
              help="Keep every site: no FILTER, minor-allele or missing-call filter.")
@click.option("--dry-run", is_flag=True,
              help="Check and filter, report what would be stored, and send nothing.")
@click.option("--replace-unfinished", is_flag=True,
              help="Abandon your unfinished set of the same name first (an earlier run that "
                   "was stopped).")
@click.option("--workdir", type=click.Path(file_okay=False, path_type=Path),
              help="Where to write the pieces: a folder only you can write to (default: a "
                   "temporary folder).")
@click.option("-p", "--profile", default=DEFAULT_PROFILE, show_default=True,
              help="Credentials profile to use.")
def upload(genome: str, vcfs: tuple[Path, ...], name: str, description: str | None,
           citation: str | None, doi: str | None, source_url: str | None,
           accessions: Path | None, keep_samples: Path | None, min_maf: float,
           max_missing: float, all_sites: bool, dry_run: bool, replace_unfinished: bool,
           workdir: Path | None, profile: str) -> None:
    """Load VCFS into GENOME as a variant set, keeping genotypes only.

    GENOME is a ready genome version, NAME.vN, with a browser build. VCFS are one or more VCFs of
    the same samples on that genome (e.g. one per chromosome), sorted by position. Prints one
    line, the set's number, id, samples, variants and pieces. Exits 3 when the VCF can't be
    stored (another assembly, unsorted, no genotypes, an unknown accession) or Bloom refuses the
    set; 4 while an unfinished set of the same name is loading; 1 for a network or server
    error, worth retrying.
    """
    named = NAMED.fullmatch(genome)
    if (named is None or named["version"] is None
            or not _files.NAME_RULE.match(named["name"])):
        raise click.UsageError(f"GENOME must be a genome version, NAME.vN ({_files.NAME_HELP}).")
    require_htslib("genome variants upload")
    filters = _vcf.Filters(
        pass_only=not all_sites, min_maf=None if all_sites else min_maf,
        max_missing=None if all_sites else max_missing,
        keep=None if keep_samples is None else _checked(_samples.keep_list, keep_samples),
    )
    mapping = {} if accessions is None else _checked(_samples.accession_map, accessions)
    conn = _session.connect(profile)
    if not dry_run and conn.role != WRITER_ROLE:
        raise click.ClickException(
            f"this login signs in as {conn.role or 'no role'}; loading a variant set needs a "
            f"writer ({WRITER_ROLE}) login. Nothing was started."
        )
    version = ready_version(conn.client, named["name"], named["version"],
                            "only a ready version takes variant sets. Nothing was started.")
    exact = f"{named['name']}.v{version['version']}"
    build = _reference.ready_build(conn.client, version, exact)
    _samples.check_accessions(conn.client, mapping)
    if not dry_run:
        _clear_name(conn.client, version["id"], exact, name, replace_unfinished)
    if workdir is not None:
        workdir.mkdir(parents=True, exist_ok=True)
    with stop_signals_interrupt(), tempfile.TemporaryDirectory(
            prefix="bloomctl-variants-", dir=workdir) as tmp:
        run = {"conn": conn}
        written = _prepare(run, profile, build, exact, list(vcfs), filters, Path(tmp))
        rows = _checked(_samples.rows, written.samples, mapping)
        _report(written, rows, dry_run)
        if dry_run:
            return
        started = _start(run["conn"].client, version["id"], exact, name, filters, description,
                         citation, doi, source_url)
        try:
            sent = _upload_pieces(run, profile, started, written)
            _add_samples(run["conn"].client, started["variant_set_id"], rows)
            _finish(run["conn"].client, started["variant_set_id"], written, sent)
        except BaseException:
            if _abandon(run["conn"].client, started, exact) != "ready":
                raise
    click.echo(f"{exact} variant set s{started['set_number']} (id {started['variant_set_id']}): "
               f"{visible(name)}, {len(rows):,} samples, {written.kept:,} variants, "
               f"{len(written.pieces)} piece(s)")


def _checked(read, *args):
    """Run a file check; its problem stops the command with exit 3."""
    try:
        return read(*args)
    except _vcf.VcfProblem as exc:
        raise Unavailable(f"{visible(str(exc))}. Nothing was started.") from exc


def _clear_name(client: Any, version_id: int, exact: str, name: str, replace: bool) -> None:
    """Refuse a name a ready set holds; an unfinished set of it is abandoned when asked (and the
    caller started it), otherwise the command waits for it (exit 4)."""
    from ..._postgrest import queried

    sets = queried(
        "the version's variant sets",
        lambda: client.table("genome_variant_sets").select("id, set_number, name, status")
        .eq("version_id", version_id).in_("status", ["uploading", "ready"]).execute().data,
    ) or []
    same = next((s for s in sets if s["name"].lower() == name.lower()), None)
    if same is None:
        return
    label = f"{exact}'s variant set s{same['set_number']} named {visible(same['name'])}"
    if same["status"] == "uploading":
        if not replace:
            raise InProgress(f"{label} is unfinished. If no other run is loading it (an earlier "
                             "run was stopped), run again with --replace-unfinished.")
        _rpc(client, f"abandon unfinished set s{same['set_number']}",
             "abandon_genome_variant_set", {"p_set_id": same["id"]})
        click.echo(f"Abandoned {label}.", err=True)
        return
    raise Unavailable(f"{exact} already has variant set s{same['set_number']} named "
                      f"{visible(same['name'])}; choose another --name. Nothing was started.")


def _prepare(run, profile, build, exact, vcfs, filters, tmp: Path) -> _vcf.Written:
    reference_dir, out = tmp / "reference", tmp / "pieces"
    reference_dir.mkdir()
    out.mkdir()
    with _transfer.open_client() as http:
        run["conn"], reference = _reference.fetch(http, run["conn"], profile, build, exact,
                                                  reference_dir)
    click.echo(f"Downloaded {exact}'s sequence, checked against Bloom's record.", err=True)
    try:
        return _vcf.write(vcfs, reference.lengths, reference.sequence, filters, out)
    except _vcf.VcfProblem as exc:
        raise Unavailable(f"{visible(str(exc))}. Nothing was started.") from exc


def _report(written: _vcf.Written, rows: list[dict], dry_run: bool) -> None:
    """Per contig: sites read and kept; then the pieces and their size."""
    lead = "Would store" if dry_run else "Storing"
    for contig, stats in written.contigs.items():
        click.echo(f"  {visible(contig)}: {stats.kept:,} of {stats.read:,} sites kept", err=True)
    size = sum(p.stat().st_size + Path(f"{p}.csi").stat().st_size for p in written.pieces)
    mapped = sum(1 for r in rows if r["accession"] is not None)
    click.echo(f"{lead} {written.kept:,} sites of {len(rows):,} samples ({mapped:,} linked to "
               f"accessions) in {len(written.pieces)} piece(s), {size / 1024**2:,.1f} MB.",
               err=True)
    if written.ref_examples:
        click.echo(f"REF alleles differing from the genome (within the allowed share): "
                   f"{', '.join(written.ref_examples)}", err=True)


def _start(client, version_id, exact, name, filters, description, citation, doi, source_url):
    args = {"p_version_id": version_id, "p_name": name, "p_filters": filters.record(),
            "p_cli_version": __version__, "p_description": description,
            "p_citation": citation, "p_doi": doi, "p_source_url": source_url}
    try:
        rows = _rpc(client, f"start a variant set of {exact}", "start_genome_variant_set", args)
    except Transient as exc:
        raise Transient(f"{exc.message} If Bloom started the set anyway, add "
                        "--replace-unfinished.") from exc
    rows = rows if isinstance(rows, list) else [rows]
    if not rows:
        raise click.ClickException("Bloom did not return the new set. Nothing was sent.")
    return rows[0]


def _upload_pieces(run: dict[str, Any], profile: str, started: dict[str, Any],
                   written: _vcf.Written) -> list[_files.Prepared]:
    """Send every piece and index; returns them with their SHA-256 and size."""
    sent = []
    with _transfer.open_client() as http:
        for path in (f for p in written.pieces for f in (p, Path(f"{p}.csi"))):
            prepared = _files.Prepared(path, _files.sha256_of(path), path.stat().st_size)
            run["conn"] = send(http, run["conn"], profile, f"{started['folder']}/{path.name}",
                               prepared, path.name, CONTENT_TYPES[path.suffix])
            sent.append(prepared)
    return sent


def _add_samples(client: Any, set_id: int, rows: list[dict]) -> None:
    for batch in _samples.batches(rows):
        for attempt in range(1, SAMPLE_SEND_TRIES + 1):
            try:
                _rpc(client, "add samples", "add_genome_variant_samples",
                     {"p_set_id": set_id, "p_samples": batch})
                break
            except Transient:
                if attempt == SAMPLE_SEND_TRIES:
                    raise


def _finish(client: Any, set_id: int, written: _vcf.Written,
            sent: list[_files.Prepared]) -> None:
    files = {f.path.name: {"sha256": f.sha256, "bytes": f.size} for f in sent}
    for piece, contigs in zip(written.pieces, written.piece_contigs):
        files[piece.name]["contigs"] = contigs
    _rpc(client, "finish the variant set", "finish_genome_variant_set", {
        "p_set_id": set_id, "p_files": files, "p_sample_count": len(written.samples),
        "p_variant_count": written.kept,
    })


def _abandon(client: Any, started: dict[str, Any], exact: str) -> str | None:
    """Abandon a failed set and say so; returns its status, "ready" when a finish whose answer
    was lost went through."""
    label = f"{exact} variant set s{started['set_number']}"
    if _status_of(client, started["variant_set_id"]) == "ready":
        return "ready"
    try:
        client.rpc("abandon_genome_variant_set",
                   {"p_set_id": started["variant_set_id"]}).execute()
    except Exception:  # noqa: BLE001 - the original failure is the one to report
        state = _status_of(client, started["variant_set_id"])
        if state != "ready":
            click.echo(f"{label} could not be abandoned and is {state or 'in an unknown state'}.",
                       err=True)
        return state
    click.echo(f"{label} was abandoned; run the same command again to load it.", err=True)
    return "abandoned"


def _status_of(client: Any, set_id: int) -> str | None:
    try:
        rows = client.table("genome_variant_sets").select("status").eq("id", set_id) \
            .execute().data
    except Exception:  # noqa: BLE001 - only used to settle an earlier failure
        return None
    return rows[0]["status"] if rows else None

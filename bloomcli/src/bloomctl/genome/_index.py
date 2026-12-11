"""Building a genome version's browser files from its stored FASTA and GTF.

The genome browser reads a genome by region, so it needs the FASTA in block gzip (bgzip) with its
.fai and .gzi indexes, and the genes in position order, bgzipped and tabix-indexed. The released
browser reads genes by region only from GFF3, so the GTF is turned into GFF3 (see _gff3). Those
five files, and every gene's position, make one browser build. Everything here runs before Bloom
is told anything, so a genome that can't be built starts no build.

Memory stays small for a large genome: the FASTA is streamed straight into bgzip, and the GFF3 is
sorted by keeping only each line's contig, start and place in an unzipped copy.
"""

from __future__ import annotations

import gzip
import zlib
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

import click

from . import _files, _gff3, _gtf

INSTALL_HINT = "pip install 'bloomctl[genome-index]'"
# Each file's role and its name in the build's folder, as genome_browser_build_roles() lists them.
ROLES = {
    "fasta": "genome.fa.gz",
    "fasta_fai": "genome.fa.gz.fai",
    "fasta_gzi": "genome.fa.gz.gzi",
    "gff3": "genes.gff3.gz",
    "gff3_tbi": "genes.gff3.gz.tbi",
}
# Bloom takes at most this many genes in one call.
GENE_BATCH = 5000
# The longest contig a tabix (.tbi) index can hold.
MAX_CONTIG_BASES = 2**29 - 1


class IndexProblem(ValueError):
    """The version's files can't make a browser build; nothing was sent."""


@dataclass(frozen=True)
class Built:
    files: dict[str, _files.Prepared]
    genes: list[dict[str, Any]]
    # What is worth saying about the GTF but not refusing.
    notes: list[str] = field(default_factory=list)


def require_htslib(command: str = "genome index") -> Any:
    """pysam, which carries htslib; a clear instruction when the extra isn't installed."""
    try:
        import pysam
    except ImportError as exc:
        raise click.ClickException(
            f"`{command}` needs htslib, which comes with an optional extra: {INSTALL_HINT}"
        ) from exc
    return pysam


def tool_versions() -> dict[str, str]:
    from .. import __version__

    pysam = require_htslib()
    return {"bloomctl": __version__, "pysam": pysam.__version__,
            "htslib": pysam.version.__htslib_version__}


def batches(genes: list[dict[str, Any]]) -> Iterator[list[dict[str, Any]]]:
    for start in range(0, len(genes), GENE_BATCH):
        yield genes[start:start + GENE_BATCH]


def build(fasta_gz: Path, gtf_gz: Path, out: Path, work: Path) -> Built:
    """The five files in `out` and the GTF's genes; `work` holds the unzipped GFF3 meanwhile."""
    pysam = require_htslib()
    work.mkdir(parents=True, exist_ok=True)
    try:
        lengths = _gtf.contig_lengths(fasta_gz)
        too_long = [c for c, n in lengths.items() if n > MAX_CONTIG_BASES]
        if too_long:
            raise IndexProblem(f"contigs over {MAX_CONTIG_BASES:,} bases, the most the browser's "
                               f"gene index can hold: {_gtf.names(too_long)}")
        _bgzip_fasta(fasta_gz, out / ROLES["fasta"])
        pysam.faidx(str(out / ROLES["fasta"]))
        _same_contigs(_fai_lengths(out / ROLES["fasta_fai"]), lengths)
        notes: list[str] = []
        genes = _sorted_gff3(gtf_gz, lengths, work / "genes.gff3", out / ROLES["gff3"], notes)
        pysam.tabix_index(str(out / ROLES["gff3"]), preset="gff", force=True)
    except _gtf.GtfProblem as exc:
        raise IndexProblem(str(exc)) from exc
    except (OSError, EOFError, zlib.error, pysam.utils.SamtoolsError) as exc:
        raise IndexProblem(f"htslib could not index the files: {exc}") from exc
    files = {role: _prepared(out / name) for role, name in ROLES.items()}
    return Built(files=files, genes=genes, notes=notes)


def _bgzip_fasta(source: Path, dest: Path) -> None:
    """Stream the stored FASTA into bgzip, refusing one that unpacks past the limit."""
    from pysam.libcbgzf import BGZFile

    read = 0
    with gzip.open(source, "rb") as src, BGZFile(str(dest), "wb") as dst:
        for block in iter(lambda: src.read(_files.READ_BYTES), b""):
            read += len(block)
            if read > _gtf.MAX_UNPACKED_BYTES:
                raise _gtf.GtfProblem(f"the FASTA unpacks to more than "
                                      f"{_gtf.MAX_UNPACKED_BYTES // 1024**3} GB")
            dst.write(block)


def _fai_lengths(fai: Path) -> dict[str, int]:
    rows = (line.split(b"\t") for line in fai.read_bytes().splitlines() if line)
    return {row[0].decode("utf-8", "backslashreplace"): int(row[1]) for row in rows}


def _same_contigs(indexed: dict[str, int], checked: dict[str, int]) -> None:
    """htslib's contigs must be the ones the FASTA check read; names the first that differs."""
    if indexed == checked:
        return
    differs = next(c for c in [*checked, *indexed] if indexed.get(c) != checked.get(c))
    raise IndexProblem(f"htslib reads contig {_gtf.quoted(differs)} as "
                       f"{indexed.get(differs, 'missing')}, the FASTA check as "
                       f"{checked.get(differs, 'missing')} bases")


def _sorted_gff3(source: Path, lengths: dict[str, int], plain: Path,
                 dest: Path, notes: list[str]) -> list[dict[str, Any]]:
    """Check the GTF, read its genes, and write it as GFF3, bgzipped in position order.

    One pass checks every record and writes its GFF3 line, unzipped, to `plain`, keeping per
    line only its contig's place in the FASTA, its start, its level (a gene before its
    transcripts before their parts) and where it sits in `plain`; the gene and transcript lines
    follow once every line is read. A stable sort of those keys gives the order; the lines are
    then copied from `plain` into `dest`. The GTF's `#!` header lines follow `##gff-version 3`.
    What is worth saying but not refusing goes in `notes`.
    """
    import numpy
    from pysam.libcbgzf import BGZFile

    rank = {contig: i for i, contig in enumerate(lengths)}
    keys = {"rank": array("I"), "start": array("Q"), "level": array("B")}
    offsets, sizes = array("Q"), array("I")
    headers: list[bytes] = []
    reader, converter = _gtf.GeneReader(), _gff3.Converter()

    with _gtf.open_binary(source) as fh, plain.open("wb") as copy:
        def keep(contig: str, start: int, level: int, line: bytes) -> None:
            keys["rank"].append(rank[contig])
            keys["start"].append(start)
            keys["level"].append(level)
            offsets.append(copy.tell())
            sizes.append(len(line))
            copy.write(line)

        for _, _, columns in _gtf.records(_keep_headers(_gtf.lines(fh, "GTF"), headers),
                                          lengths):
            reader.add(columns)
            line = converter.line(columns)
            if line is not None:
                keep(columns[0], int(columns[3]), _gff3.PART, line)
        genes = reader.result()
        for parent in converter.parents(reader, genes):
            keep(*parent)
    notes.extend(reader.notes + converter.notes)
    order = numpy.lexsort((numpy.frombuffer(keys["level"], dtype=numpy.uint8),
                           numpy.frombuffer(keys["start"], dtype=numpy.uint64),
                           numpy.frombuffer(keys["rank"], dtype=numpy.uint32)))
    with plain.open("rb") as copy, BGZFile(str(dest), "wb") as out:
        out.write(_gff3.HEADER)
        for header in headers:
            out.write(header + b"\n")
        for i in order:
            copy.seek(offsets[i])
            out.write(copy.read(sizes[i]))
    plain.unlink()
    return genes


def _keep_headers(numbered: Iterator[tuple[int, int, bytes]], headers: list[bytes]
                  ) -> Iterator[tuple[int, int, bytes]]:
    """Pass every line on, keeping the `#!` header lines that come before the first record,
    checked like any line and without `<` or `>`."""
    seen_record = False
    for item in numbered:
        raw = item[2]
        if not seen_record and raw.startswith(b"#!"):
            text = _gtf._text(raw, item[0], "GTF")
            headers.append(_gff3.column(text).encode())
        elif raw.strip() and not raw.startswith(b"#"):
            seen_record = True
        yield item


def _prepared(path: Path) -> _files.Prepared:
    size = path.stat().st_size
    if size > _files.MAX_OBJECT_BYTES:
        raise IndexProblem(
            f"{path.name} is {size / 1024**2:,.0f} MB; Bloom stores genome files of at most "
            f"{_files.MAX_OBJECT_BYTES / 1024**2:,.0f} MB"
        )
    return _files.Prepared(path=path, sha256=_files.sha256_of(path), size=size)

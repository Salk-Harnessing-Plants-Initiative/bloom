"""A tiny real genome (bgzip FASTA + tabix GFF3, as bloomctl genome index writes them) and
the rows Bloom holds for it, for the genome tool tests."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pysam

FOLDER = "tiny/v1/browser/b1"
BUILD_ID = 5
VERSION_ID = 9
# G1 (+): CDS 11..19 + 31..39 codes M K P G F *.
G1_CDS = "ATGAAACCC" + "GGGTTTTAA"
G1_PROTEIN = "MKPGF*"
# G2 (-): its CDS (5' to 3') is M A W A *, stored reverse-complemented at 161..175.
G2_CDS = "ATGGCATGGGCTTGA"
G2_PROTEIN = "MAWA*"
_FLIP = str.maketrans("ACGT", "TGCA")


def _chr1() -> str:
    bases = list("C" * 300)
    bases[10:19] = G1_CDS[:9]
    bases[30:39] = G1_CDS[9:]
    bases[160:175] = G2_CDS.translate(_FLIP)[::-1]
    bases[240:250] = "AAAAAGGGGG"
    return "".join(bases)


CHR1 = _chr1()
CHR2 = "ACGT" * 10

GFF3 = [
    ("chr1", "gene", 11, 100, "+", "ID=gene:G1;Name=MYB41"),
    ("chr1", "transcript", 11, 100, "+", "ID=transcript:G1.1;Parent=gene:G1"),
    ("chr1", "exon", 11, 25, "+", "Parent=transcript:G1.1"),
    ("chr1", "CDS", 11, 19, "+", "Parent=transcript:G1.1"),
    ("chr1", "CDS", 31, 39, "+", "Parent=transcript:G1.1"),
    ("chr1", "gene", 151, 240, "-", "ID=gene:G2"),
    ("chr1", "transcript", 151, 240, "-", "ID=transcript:G2.1;Parent=gene:G2"),
    ("chr1", "CDS", 161, 175, "-", "Parent=transcript:G2.1"),
    ("chr2", "gene", 5, 20, ".", "ID=gene:G3"),
]

ANNOTATION = {
    "format": "bloom-annotation/1",
    "genes": {
        "G1": {
            "name": "MYB41",
            "description": "MYB domain protein 41",
            "terms": ["GO:0010345", "map00073"],
            "kos": ["K09422"],
        }
    },
    "terms": {
        "GO:0010345": {"kind": "BP", "name": "suberin biosynthetic process"},
        "map00073": {"kind": "KEGG", "name": "Cutin, suberine and wax biosynthesis"},
    },
}


def build_files(work: Path) -> dict[str, bytes]:
    """The five browser files, by file name."""
    fasta = work / "genome.fa"
    fasta.write_text(f">chr1\n{CHR1}\n>chr2\n{CHR2}\n")
    pysam.tabix_compress(str(fasta), str(work / "genome.fa.gz"), force=True)
    pysam.faidx(str(work / "genome.fa.gz"))
    gff = work / "genes.gff3"
    lines = ["##gff-version 3"] + [
        f"{c}\tbloom\t{t}\t{s}\t{e}\t.\t{st}\t.\t{a}" for c, t, s, e, st, a in GFF3
    ]
    gff.write_text("\n".join(lines) + "\n")
    pysam.tabix_index(str(gff), preset="gff", force=True)
    names = ["genome.fa.gz", "genome.fa.gz.fai", "genome.fa.gz.gzi"]
    names += ["genes.gff3.gz", "genes.gff3.gz.tbi"]
    return {name: (work / name).read_bytes() for name in names}


ROLE_NAMES = {
    "fasta": "genome.fa.gz",
    "fasta_fai": "genome.fa.gz.fai",
    "fasta_gzi": "genome.fa.gz.gzi",
    "gff3": "genes.gff3.gz",
    "gff3_tbi": "genes.gff3.gz.tbi",
}


def _record(data: bytes) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def annotation_bytes() -> bytes:
    return gzip.compress(json.dumps(ANNOTATION).encode())


def tables(files: dict[str, bytes]) -> dict[str, list[dict]]:
    annotation = annotation_bytes()
    return {
        "genome_references": [{"id": 3, "name": "tiny"}],
        "genome_reference_versions": [
            {"id": VERSION_ID, "genome_id": 3, "version": 1, "status": "ready"},
            {"id": 8, "genome_id": 3, "version": 2, "status": "withdrawn"},
        ],
        "genome_browser_builds": [
            {
                "id": BUILD_ID,
                "version_id": VERSION_ID,
                "build": 1,
                "status": "ready",
                "folder": FOLDER,
                "files": {r: _record(files[n]) for r, n in ROLE_NAMES.items()},
                "gene_count": 3,
            }
        ],
        "genome_browser_genes": [
            _gene("G1", "MYB41", "chr1", 11, 100, "+"),
            _gene("G2", None, "chr1", 151, 240, "-"),
            _gene("G3", None, "chr2", 5, 20, "."),
        ],
        "genome_annotation_builds": [
            {
                "id": 21,
                "version_id": VERSION_ID,
                "source": "eggnog",
                "build": 1,
                "status": "ready",
                "file_path": "tiny/v1/annotation/eggnog-b1.json.gz",
                "file_sha256": hashlib.sha256(annotation).hexdigest(),
                "file_bytes": len(annotation),
                "gene_count": 1,
                "term_count": 2,
            }
        ],
    }


def _gene(gene_id, name, contig, start, end, strand) -> dict:
    return {
        "browser_build_id": BUILD_ID,
        "gene_id": gene_id,
        "gene_name": name,
        "contig": contig,
        "gene_start": start,
        "gene_end": end,
        "strand": strand,
    }


def stored(files: dict[str, bytes]) -> dict[tuple[str, str], bytes]:
    """What the fake storage holds: the build's files and the annotation file."""
    out = {
        ("genome-references", f"{FOLDER}/{name}"): data for name, data in files.items()
    }
    out[("genome-references", "tiny/v1/annotation/eggnog-b1.json.gz")] = (
        annotation_bytes()
    )
    return out

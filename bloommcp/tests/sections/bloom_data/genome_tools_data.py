"""A tiny real genome (bgzip FASTA + tabix GFF3, as bloomctl genome index writes them) and
the rows Bloom holds for it, for the genome tool tests."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pysam
import pytest

from bloom_mcp.contract.errors import BloomMCPError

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

# chr3 holds the harder gene models.
# H1, a Helixer-style gene: H1.t1 codes M P K G F * (CDS 11..19 + 31..39, its stop also on
# a stop_codon line inside the CDS); H1.t2 skips 17..19 and codes M P G F *.
HELIXER = "Chr3_g000010"
H1_T1_PROTEIN = "MPKGF*"
H1_T2_PROTEIN = "MPGF*"
# P1 (+): a partial model whose CDS starts one base into a codon (phase 1): C|GCA TGG TAA.
P1_PROTEIN = "AW*"
# P2 (-): two CDS parts, the 5'-most (highest) at phase 2: TT|G CCT GG + T GA -> A W *.
P2_STRAND_SENSE = "TTGCCTGG" + "TGA"
# S1 (+): CDS 141..146 then a stop_codon line 147..149, as Ensembl and NCBI GTFs write it.
S1_PROTEIN = "MK*"


def _rc(bases: str) -> str:
    return bases.translate(_FLIP)[::-1]


def _chr1() -> str:
    bases = list("C" * 300)
    bases[10:19] = G1_CDS[:9]
    bases[30:39] = G1_CDS[9:]
    bases[160:175] = G2_CDS.translate(_FLIP)[::-1]
    bases[240:250] = "AAAAAGGGGG"
    return "".join(bases)


def _chr3() -> str:
    bases = list("C" * 220)
    bases[10:19] = "ATGCCCAAA"
    bases[30:39] = "GGGTTTTAG"
    bases[60:70] = "CGCATGGTAA"
    bases[100:103] = _rc(P2_STRAND_SENSE[8:])
    bases[110:118] = _rc(P2_STRAND_SENSE[:8])
    bases[140:149] = "ATGAAATAA"
    bases[170:176] = "ATGAAA"
    return "".join(bases)


CHR1 = _chr1()
CHR2 = "ACGT" * 10
CHR3 = _chr3()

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
    ("chr3", "gene", 11, 39, "+", f"ID=gene:{HELIXER}"),
    (
        "chr3",
        "transcript",
        11,
        39,
        "+",
        f"ID=transcript:{HELIXER}.t1;Parent=gene:{HELIXER}",
    ),
    (
        "chr3",
        "transcript",
        11,
        39,
        "+",
        f"ID=transcript:{HELIXER}.t2;Parent=gene:{HELIXER}",
    ),
    ("chr3", "CDS", 11, 19, "+", f"Parent=transcript:{HELIXER}.t1"),
    ("chr3", "CDS", 11, 16, "+", f"Parent=transcript:{HELIXER}.t2"),
    ("chr3", "CDS", 31, 39, "+", f"Parent=transcript:{HELIXER}.t1"),
    ("chr3", "CDS", 31, 39, "+", f"Parent=transcript:{HELIXER}.t2"),
    ("chr3", "stop_codon", 37, 39, "+", f"Parent=transcript:{HELIXER}.t1"),
    ("chr3", "gene", 61, 70, "+", "ID=gene:P1"),
    ("chr3", "transcript", 61, 70, "+", "ID=transcript:P1.1;Parent=gene:P1"),
    ("chr3", "CDS", 61, 70, "+", "Parent=transcript:P1.1", "1"),
    ("chr3", "gene", 101, 118, "-", "ID=gene:P2"),
    ("chr3", "transcript", 101, 118, "-", "ID=transcript:P2.1;Parent=gene:P2"),
    ("chr3", "CDS", 101, 103, "-", "Parent=transcript:P2.1", "0"),
    ("chr3", "CDS", 111, 118, "-", "Parent=transcript:P2.1", "2"),
    ("chr3", "gene", 141, 149, "+", "ID=gene:S1"),
    ("chr3", "transcript", 141, 149, "+", "ID=transcript:S1.1;Parent=gene:S1"),
    ("chr3", "CDS", 141, 146, "+", "Parent=transcript:S1.1"),
    ("chr3", "stop_codon", 147, 149, "+", "Parent=transcript:S1.1"),
    # A trans-spliced transcript: bloomctl gives the gene a strand and the transcript ".".
    ("chr3", "gene", 171, 186, "+", "ID=gene:T1"),
    ("chr3", "transcript", 171, 186, ".", "ID=transcript:T1.1;Parent=gene:T1"),
    ("chr3", "CDS", 171, 176, "+", "Parent=transcript:T1.1"),
    ("chr3", "CDS", 181, 186, "-", "Parent=transcript:T1.1"),
]

ANNOTATION = {
    "format": "bloom-annotation/1",
    "genes": {
        "G1": {
            "name": "MYB41",
            "description": "MYB domain protein 41",
            "terms": ["GO:0010345", "map00073"],
            "kos": ["K09422"],
        },
        HELIXER: {"name": None, "description": "kinase", "terms": ["GO:0016301"]},
    },
    "terms": {
        "GO:0010345": {"kind": "BP", "name": "suberin biosynthetic process"},
        "map00073": {"kind": "KEGG", "name": "Cutin, suberine and wax biosynthesis"},
        "GO:0016301": {"kind": "MF", "name": "kinase activity"},
    },
}


def build_files(work: Path, gff3: list[tuple] = GFF3) -> dict[str, bytes]:
    """The five browser files, by file name."""
    fasta = work / "genome.fa"
    fasta.write_text(f">chr1\n{CHR1}\n>chr2\n{CHR2}\n>chr3\n{CHR3}\n")
    pysam.tabix_compress(str(fasta), str(work / "genome.fa.gz"), force=True)
    pysam.faidx(str(work / "genome.fa.gz"))
    gff = work / "genes.gff3"
    lines = ["##gff-version 3"] + [_gff3_line(*row) for row in gff3]
    gff.write_text("\n".join(lines) + "\n")
    pysam.tabix_index(str(gff), preset="gff", force=True)
    names = ["genome.fa.gz", "genome.fa.gz.fai", "genome.fa.gz.gzi"]
    names += ["genes.gff3.gz", "genes.gff3.gz.tbi"]
    return {name: (work / name).read_bytes() for name in names}


def _gff3_line(contig, kind, start, end, strand, attrs, phase=None) -> str:
    phase = phase or ("0" if kind == "CDS" else ".")
    return f"{contig}\tbloom\t{kind}\t{start}\t{end}\t.\t{strand}\t{phase}\t{attrs}"


ROLE_NAMES = {
    "fasta": "genome.fa.gz",
    "fasta_fai": "genome.fa.gz.fai",
    "fasta_gzi": "genome.fa.gz.gzi",
    "gff3": "genes.gff3.gz",
    "gff3_tbi": "genes.gff3.gz.tbi",
}


def record(data: bytes) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def annotation_bytes() -> bytes:
    return gzip.compress(json.dumps(ANNOTATION).encode())


def tables(files: dict[str, bytes]) -> dict[str, list[dict]]:
    annotation = annotation_bytes()
    return {
        # Orthologs (genes, assemblies, species) are added by gene_orthologs_data.
        "genes": [],
        "assemblies": [],
        "species": [],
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
                "files": {r: record(files[n]) for r, n in ROLE_NAMES.items()},
                "gene_count": 8,
            }
        ],
        "genome_browser_genes": [
            _gene("G1", "MYB41", "chr1", 11, 100, "+"),
            _gene("G2", None, "chr1", 151, 240, "-"),
            _gene("G3", None, "chr2", 5, 20, "."),
            _gene(HELIXER, None, "chr3", 11, 39, "+"),
            _gene("P1", None, "chr3", 61, 70, "+"),
            _gene("P2", None, "chr3", 101, 118, "-"),
            _gene("S1", None, "chr3", 141, 149, "+"),
            _gene("T1", None, "chr3", 171, 186, "+"),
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
                "gene_count": 2,
                "term_count": 3,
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


def refused(call, params) -> str:
    """The error a tool call is refused with, as code, message and remedy."""
    with pytest.raises(BloomMCPError) as err:
        call(params)
    return f"{err.value.code}: {err.value.message} {err.value.remedy}"

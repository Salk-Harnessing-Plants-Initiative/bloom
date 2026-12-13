"""A tiny variant set on the tiny genome: two GT-only VCF pieces with .csi indexes, as
bloomctl genome variants upload writes them, and the rows Bloom holds for it."""

from __future__ import annotations

from pathlib import Path

import pysam
from genome_tools_data import VERSION_ID, record

SET_ID = 40
SET_FOLDER = "tiny/v1/variants/s1"
SAMPLES = ["S1", "S2", "S3", "S4"]
FILTERS = {
    "genotypes": "GT only",
    "pass_only": True,
    "min_maf": 0.05,
    "max_missing": 0.2,
    "samples": "all",
}
_HEADER = [
    "##fileformat=VCFv4.2",
    '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
    "##contig=<ID=chr1,length=300>",
    "##contig=<ID=chr3,length=220>",
    "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t" + "\t".join(SAMPLES),
]
# Piece 1: chr1. G1 (MYB41) is chr1:11..100.
PIECE_1 = [
    ("chr1", 5, "rs1", "C", "T", ["0/0", "0/1", "1/1", "./."]),
    ("chr1", 15, ".", "A", "G,T", ["0/1", "0/2", "1|1", "0/0"]),
    ("chr1", 120, ".", "C", "A", ["0/0", "0/0", "0/1", "0/0"]),
    ("chr1", 250, ".", "G", "C", ["1/1", "1/1", "1/1", "0/1"]),
]
# Piece 2: chr3.
PIECE_2 = [("chr3", 50, ".", "C", "G", ["0/1", "0/0", "./.", "0/0"])]


def _line(contig, pos, vid, ref, alt, gts) -> str:
    return "\t".join([contig, str(pos), vid, ref, alt, ".", "PASS", ".", "GT", *gts])


def build_pieces(work: Path) -> dict[str, bytes]:
    """Both pieces and their indexes, by file name."""
    out = {}
    for number, rows in ((1, PIECE_1), (2, PIECE_2)):
        name = f"variants.{number:04d}.vcf.gz"
        plain = work / f"piece{number}.vcf"
        plain.write_text("\n".join(_HEADER + [_line(*r) for r in rows]) + "\n")
        pysam.tabix_compress(str(plain), str(work / name), force=True)
        pysam.tabix_index(
            str(work / name),
            preset="vcf",
            csi=True,
            force=True,
            index=str(work / f"{name}.csi"),
        )
        out[name] = (work / name).read_bytes()
        out[f"{name}.csi"] = (work / f"{name}.csi").read_bytes()
    return out


def files_record(pieces: dict[str, bytes]) -> dict:
    contigs = {"variants.0001.vcf.gz": ["chr1"], "variants.0002.vcf.gz": ["chr3"]}
    out = {}
    for name, data in pieces.items():
        out[name] = record(data)
        if name in contigs:
            out[name]["contigs"] = contigs[name]
    return out


def variant_set(pieces: dict[str, bytes], **changes) -> dict:
    row = {
        "id": SET_ID,
        "version_id": VERSION_ID,
        "set_number": 1,
        "name": "Tiny panel",
        "description": None,
        "citation": "Doe et al. 2026",
        "doi": "10.1234/tiny",
        "source_url": None,
        "status": "ready",
        "filters": dict(FILTERS),
        "folder": SET_FOLDER,
        "files": files_record(pieces),
        "sample_count": len(SAMPLES),
        "variant_count": len(PIECE_1) + len(PIECE_2),
    }
    row.update(changes)
    return row


def sample_rows() -> list[dict]:
    accession = {"S1": 1, "S2": 1, "S3": 2}
    return [
        {"variant_set_id": SET_ID, "sample_name": s, "accession_id": accession.get(s)}
        for s in SAMPLES
    ]


ACCESSIONS = [{"id": 1, "name": "Col-0"}, {"id": 2, "name": "Ler-0"}]


def add_to(db, storage, pieces: dict[str, bytes]) -> None:
    """Put the set's rows and files behind the genome fixture's ports."""
    db.tables["genome_variant_sets"] = [variant_set(pieces)]
    db.tables["genome_variant_samples"] = sample_rows()
    db.tables["accessions"] = [dict(a) for a in ACCESSIONS]
    for name, data in pieces.items():
        storage.files[("genome-references", f"{SET_FOLDER}/{name}")] = data

"""A second tiny genome (tiny2) and one orthogroup across both, for the ortholog tests.

OG1: G1 (MYB41, the query) and its paralog G2 in tiny; Q1 (same protein as G1) and
AT4G28110 (stored as AT4G28110.Araport11.447 in genes) in tiny2; a maize gene with no
Bloom genome; and a gene whose assembly has no species, as one Lotus gene on prod.
"""

from __future__ import annotations

from genome_tools_data import HELIXER, ROLE_NAMES, record

TINY2_FOLDER = "tiny2/v1/browser/b1"
TINY2_BUILD_ID = 15
TINY2_VERSION_ID = 19
ARABIDOPSIS = "AT4G28110.Araport11.447"
MAIZE = "Zmay.B73v5.HPIv3.chr1.g000010"
STRAY = "Ljap.Gifu.HPI3.stray.g000001"

# Q1 has G1's parts (M K P G F *); AT4G28110 has G2's (M A W A *).
TINY2_GFF3 = [
    ("chr1", "gene", 11, 100, "+", "ID=gene:Q1;Name=MYB41-like"),
    ("chr1", "transcript", 11, 100, "+", "ID=transcript:Q1.1;Parent=gene:Q1"),
    ("chr1", "CDS", 11, 19, "+", "Parent=transcript:Q1.1"),
    ("chr1", "CDS", 31, 39, "+", "Parent=transcript:Q1.1"),
    ("chr1", "gene", 151, 240, "-", "ID=gene:AT4G28110"),
    (
        "chr1",
        "transcript",
        151,
        240,
        "-",
        "ID=transcript:AT4G28110.1;Parent=gene:AT4G28110",
    ),
    ("chr1", "CDS", 161, 175, "-", "Parent=transcript:AT4G28110.1"),
]


def _genes_row(gene_id, group, assembly, symbol=None) -> dict:
    return {
        "gene_id": gene_id,
        "symbol": symbol,
        "standard_name": None,
        "short_description": None,
        "ortho_group": group,
        "reference_id": assembly,
    }


def _browser_gene(gene_id, name, start, end, strand) -> dict:
    return {
        "browser_build_id": TINY2_BUILD_ID,
        "gene_id": gene_id,
        "gene_name": name,
        "contig": "chr1",
        "gene_start": start,
        "gene_end": end,
        "strand": strand,
    }


def add_orthologs(db, storage, tiny2_files: dict[str, bytes]) -> None:
    """Add tiny2, its files, and the genes, assemblies and species of OG1 and OG2."""
    t = db.tables
    t["genome_references"][0]["species_id"] = 1
    t["genome_references"].append({"id": 4, "name": "tiny2", "species_id": 2})
    t["genome_reference_versions"].append(
        {"id": TINY2_VERSION_ID, "genome_id": 4, "version": 1, "status": "ready"}
    )
    t["genome_browser_builds"].append(
        {
            "id": TINY2_BUILD_ID,
            "version_id": TINY2_VERSION_ID,
            "build": 1,
            "status": "ready",
            "folder": TINY2_FOLDER,
            "files": {r: record(tiny2_files[n]) for r, n in ROLE_NAMES.items()},
            "gene_count": 2,
        }
    )
    t["genome_browser_genes"] += [
        _browser_gene("Q1", "MYB41-like", 11, 100, "+"),
        _browser_gene("AT4G28110", None, 151, 240, "-"),
    ]
    for name, data in tiny2_files.items():
        storage.files[("genome-references", f"{TINY2_FOLDER}/{name}")] = data
    t["species"] = [
        {"id": 1, "common_name": "tiny", "genus": "Tinyus", "species": "primus"},
        {"id": 2, "common_name": "tiny two", "genus": "Tinyus", "species": "secundus"},
        {"id": 3, "common_name": "maize", "genus": "Zea", "species": "mays"},
        {
            "id": 4,
            "common_name": "arabidopsis",
            "genus": "Arabidopsis",
            "species": "thaliana",
        },
    ]
    t["assemblies"] = [
        {"id": 1, "prefix": "TNY3", "species_id": 1},
        {"id": 2, "prefix": "TN23", "species_id": 2},
        {"id": 3, "prefix": "ZMB3", "species_id": 3},
        {"id": 4, "prefix": "ATC2", "species_id": 4},
        {"id": 7, "prefix": None, "species_id": None},
    ]
    t["genes"] = [
        _genes_row("G1", "OG1", 1, "MYB41"),
        _genes_row("G2", "OG1", 1),
        _genes_row("Q1", "OG1", 2),
        _genes_row(ARABIDOPSIS, "OG1", 4),
        _genes_row(MAIZE, "OG1", 3),
        _genes_row(STRAY, "OG1", 7),
        _genes_row(HELIXER, "OG2", 1),
        _genes_row("G3", None, 1),
    ]


OG1_BY_SPECIES = {
    "Tinyus primus": 2,
    "Tinyus secundus": 1,
    "Arabidopsis thaliana": 1,
    "Zea mays": 1,
    "species not recorded": 1,
}

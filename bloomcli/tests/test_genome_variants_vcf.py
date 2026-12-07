"""bloomctl genome variants: reading a VCF once into filtered, indexed pieces (_vcf)."""

import gzip
import json

import pytest

pysam = pytest.importorskip("pysam")

from bloomctl.genome.variants import _vcf  # noqa: E402
from bloomctl.genome.variants._reference import open_reference  # noqa: E402

CHR1 = "ACGTACGTAC" * 10
CHR2 = "TTTTAAAAGG" * 3
LENGTHS = {"Chr1": len(CHR1), "Chr2": len(CHR2)}
HEADER = (
    "##fileformat=VCFv4.2\n"
    '##FILTER=<ID=LowQual,Description="Low quality">\n'
    '##INFO=<ID=DP,Number=1,Type=Integer,Description="Depth">\n'
    '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
    '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Depth">\n'
    "##contig=<ID=Chr1,length=100>\n"
)


def _ref(chrom, pos):
    return (CHR1 if chrom == "Chr1" else CHR2)[pos - 1]


def site(chrom, pos, gts, alt="T", flt="PASS", fmt="GT", ref=None):
    ref = ref or _ref(chrom, pos)
    return "\t".join([chrom, str(pos), ".", ref, alt, "50", flt, "DP=9", fmt, *gts])


def vcf(tmp_path, records, samples=("S1", "S2", "S3", "S4"), name="in.vcf.gz", header=HEADER):
    text = header + "\t".join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO",
                               "FORMAT", *samples]) + "\n" + "".join(r + "\n" for r in records)
    path = tmp_path / name
    path.write_bytes(gzip.compress(text.encode()))
    return path


@pytest.fixture
def genome(tmp_path):
    from pysam.libcbgzf import BGZFile

    fasta = tmp_path / "genome.fa.gz"
    with BGZFile(str(fasta), "wb") as fh:
        fh.write(f">Chr1\n{CHR1}\n>Chr2\n{CHR2}\n".encode())
    pysam.faidx(str(fasta))
    return open_reference(fasta)


def run(tmp_path, genome, paths, **filters):
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    return _vcf.write(paths, genome.lengths, genome.sequence, _vcf.Filters(**filters), out)


def records(piece):
    with pysam.VariantFile(str(piece)) as fh:
        return [(r.chrom, r.pos, [s["GT"] for s in r.samples.values()]) for r in fh]


# --- what is kept -------------------------------------------------------------------------


def test_common_passing_sites_are_kept_with_genotypes_only(tmp_path, genome):
    path = vcf(tmp_path, [
        site("Chr1", 2, ["0/0:5", "0/1:7", "1/1:3", "0/0:4"], fmt="GT:DP"),
        site("Chr1", 6, ["0/0:5", "0/0:7", "0/0:3", "0/1:4"], fmt="GT:DP"),
        site("Chr1", 9, ["0/1:5", "0/1:7", "1/1:3", "0/0:4"], fmt="GT:DP", flt="LowQual"),
    ])
    written = run(tmp_path, genome, [path], min_maf=0.2)
    assert [p.name for p in written.pieces] == ["variants.0001.vcf.gz"]
    assert (tmp_path / "out" / "variants.0001.vcf.gz.csi").exists()
    assert records(written.pieces[0]) == [("Chr1", 2, [(0, 0), (0, 1), (1, 1), (0, 0)])]
    assert written.contigs["Chr1"].read == 3 and written.kept == 1
    with pysam.VariantFile(str(written.pieces[0])) as fh:
        assert list(fh.header.formats) == ["GT"]
        assert dict(next(iter(fh)).info) == {"DP": 9}


def test_the_filters_used_are_in_the_header(tmp_path, genome):
    written = run(tmp_path, genome, [vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4)])])
    with gzip.open(written.pieces[0], "rt") as fh:
        line = next(x for x in fh if x.startswith("##bloom_filters="))
    assert json.loads(line.split("=", 1)[1]) == _vcf.Filters().record()


def test_the_genomes_contigs_replace_the_vcfs(tmp_path, genome):
    written = run(tmp_path, genome, [vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4)])])
    with pysam.VariantFile(str(written.pieces[0])) as fh:
        assert {c: fh.header.contigs[c].length for c in fh.header.contigs} == LENGTHS


@pytest.mark.parametrize("gts, maf_ok", [
    (["0/0", "0/0", "0/0", "0/1"], False),  # 1 of 8 copies: 0.125
    (["0/0", "0/0", "0/1", "0/1"], True),   # 2 of 8: 0.25
    (["1/1", "1/1", "1/1", "0/1"], False),  # the minor allele is REF here
    (["0", "1", "0", "1"], True),           # haploid
    (["0|1", "1|0", "0|0", "0|0"], True),   # phased
])
def test_minor_allele_frequency(tmp_path, genome, gts, maf_ok):
    path = vcf(tmp_path, [site("Chr1", 2, gts)])
    if maf_ok:
        assert run(tmp_path, genome, [path], min_maf=0.2).kept == 1
    else:
        with pytest.raises(_vcf.VcfProblem, match="no site passes"):
            run(tmp_path, genome, [path], min_maf=0.2)


def test_a_site_with_more_than_two_alleles(tmp_path, genome):
    path = vcf(tmp_path, [site("Chr1", 2, ["1/1", "2/2", "1/2", "0/0"], alt="T,G")])
    written = run(tmp_path, genome, [path], min_maf=0.3)
    assert written.kept == 1  # most common allele is 3 of 8, so MAF 0.625


def test_allele_counts_past_nine_alleles():
    counts, missing = _vcf.allele_counts(b"10/10\t0/11\t./.\n", 12)
    assert (counts[10], counts[11], counts[0], missing) == (2, 1, 1, 2)


def test_missing_calls(tmp_path, genome):
    path = vcf(tmp_path, [site("Chr1", 2, ["0/1", "./.", "1/1", "0/0"]),
                          site("Chr1", 6, ["0/1", "./.", "./.", "0/0"])])
    written = run(tmp_path, genome, [path], max_missing=0.25)
    assert [r[1] for r in records(written.pieces[0])] == [2]


def test_all_sites_keeps_everything(tmp_path, genome):
    path = vcf(tmp_path, [site("Chr1", 2, ["0/0"] * 4, flt="LowQual"),
                          site("Chr1", 6, ["./."] * 4, alt=".")])
    written = run(tmp_path, genome, [path], pass_only=False, min_maf=None, max_missing=None)
    assert written.kept == 2


def test_samples_are_cut_before_counting(tmp_path, genome):
    # Over all four samples the ALT is 2 of 8 copies; over S3 and S4 it is 2 of 4.
    path = vcf(tmp_path, [site("Chr1", 2, ["0/0", "0/0", "0/1", "0/1"])])
    written = run(tmp_path, genome, [path], min_maf=0.4, keep=("S4", "S3"))
    assert written.samples == ["S4", "S3"]
    with pysam.VariantFile(str(written.pieces[0])) as fh:
        assert list(fh.header.samples) == ["S4", "S3"]
    assert records(written.pieces[0]) == [("Chr1", 2, [(0, 1), (0, 1)])]


def test_a_sample_to_keep_must_be_in_the_vcf(tmp_path, genome):
    with pytest.raises(_vcf.VcfProblem, match="doesn't have: S9"):
        run(tmp_path, genome, [vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4)])], keep=("S9",))


def test_several_files_make_one_set(tmp_path, genome):
    one = vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4)], name="chr1.vcf.gz")
    two = vcf(tmp_path, [site("Chr2", 3, ["0/1"] * 4)], name="chr2.vcf")
    two.write_bytes(gzip.decompress(two.read_bytes()))  # a plain VCF is read too
    written = run(tmp_path, genome, [one, two])
    assert [r[:2] for r in records(written.pieces[0])] == [("Chr1", 2), ("Chr2", 3)]
    assert written.piece_contigs == [["Chr1", "Chr2"]]


def test_pieces_are_cut_by_size(tmp_path, genome, monkeypatch):
    # bgzip counts compressed bytes per 64 KB block, so a limit of 0 cuts after every record.
    monkeypatch.setattr(_vcf, "PIECE_BYTES", 0)
    path = vcf(tmp_path, [site("Chr1", p, ["0/1"] * 4) for p in (2, 6, 9)])
    written = run(tmp_path, genome, [path])
    assert [p.name for p in written.pieces] == [f"variants.000{i}.vcf.gz" for i in (1, 2, 3)]
    assert [records(p)[0][1] for p in written.pieces] == [2, 6, 9]
    assert written.piece_contigs == [["Chr1"], ["Chr1"], ["Chr1"]]
    with pysam.VariantFile(str(written.pieces[1])) as fh:
        assert [r.pos for r in fh.fetch("Chr1", 5, 7)] == [6]


# --- what is refused ----------------------------------------------------------------------


def test_a_vcf_on_another_assembly_is_refused(tmp_path, genome, monkeypatch):
    monkeypatch.setattr(_vcf, "REF_JUDGE_AFTER", 2)
    path = vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4, ref="A"),
                          site("Chr1", 3, ["0/1"] * 4, ref="A")])
    with pytest.raises(_vcf.VcfProblem, match=r"2 of 2 REF alleles .* Chr1:2 A/C"):
        run(tmp_path, genome, [path])


def test_a_few_differing_refs_are_reported_not_refused(tmp_path, genome, monkeypatch):
    monkeypatch.setattr(_vcf, "REF_MISMATCH_SHARE", 0.5)
    path = vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4, ref="A"), site("Chr1", 6, ["0/1"] * 4)])
    assert run(tmp_path, genome, [path]).ref_examples == ["Chr1:2 A/C"]


@pytest.mark.parametrize("records_, match", [
    ([site("Chr3", 2, ["0/1"] * 4, ref="A")], "contig 'Chr3' isn't in the genome"),
    ([site("Chr1", 6, ["0/1"] * 4), site("Chr1", 2, ["0/1"] * 4)], "sort the VCF first"),
    ([site("Chr1", 2, ["0/1"] * 4), site("Chr2", 2, ["0/1"] * 4), site("Chr1", 6, ["0/1"] * 4)],
     "comes back after another contig"),
    ([site("Chr1", 2, ["5:0/1"] * 4, fmt="DP:GT")], "doesn't start with GT"),
    (["Chr1\t2\t.\tC"], "has 4 columns"),
])
def test_a_bad_record_is_refused(tmp_path, genome, records_, match):
    with pytest.raises(_vcf.VcfProblem, match=match):
        run(tmp_path, genome, [vcf(tmp_path, records_)])


@pytest.mark.parametrize("header, match", [
    (HEADER.replace("length=100", "length=99"), "gives contig 'Chr1' 99 bases"),
    (HEADER + "##contig=<ID=scaffold_9,length=5>\n", "names contig 'scaffold_9'"),
])
def test_contig_lines_must_match_the_genome(tmp_path, genome, header, match):
    with pytest.raises(_vcf.VcfProblem, match=match):
        run(tmp_path, genome, [vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4)], header=header)])


def test_files_must_share_their_samples(tmp_path, genome):
    one = vcf(tmp_path, [site("Chr1", 2, ["0/1"] * 4)], name="a.vcf.gz")
    two = vcf(tmp_path, [site("Chr2", 3, ["0/1"] * 4)], samples=("S1", "S2", "S4", "S3"),
              name="b.vcf.gz")
    with pytest.raises(_vcf.VcfProblem, match="different samples"):
        run(tmp_path, genome, [one, two])


def test_a_file_without_samples_is_refused(tmp_path, genome):
    path = tmp_path / "sites.vcf"
    path.write_text(HEADER + "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")
    with pytest.raises(_vcf.VcfProblem, match="has no samples"):
        run(tmp_path, genome, [path])

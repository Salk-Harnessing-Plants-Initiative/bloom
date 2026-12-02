"""
Integration tests for `bloomctl scrna de load` adding a genotype result to a finished dataset:
- a writer can add the run, a genotype comparison per cluster (an untested one too) and its
  genes, as the command writes them;
- the website (as bloom_user) and Claude's scrna_de tool (as bloom_agent) read them back the way
  they read genotype comparisons: complete runs, group_kind 'genotype';
- the pipeline account still can't add DE to a finished dataset.

LOCAL ONLY: `pg_conn` connects as `supabase_admin` (BYPASSRLS) and every test rolls back.
"""

import pytest

from tests.integration import _scrna_pipeline_load as load

psycopg = pytest.importorskip("psycopg")
Jsonb = psycopg.types.json.Jsonb

METHOD = "NB GLM-within-cluster"
HASH = "c" * 64


@pytest.fixture
def cur(pg_conn):
    with pg_conn.cursor() as c:
        yield c
    pg_conn.rollback()


@pytest.fixture
def pipeline(cur):
    return load.user(cur, workflows=True)


@pytest.fixture
def dataset(cur, pipeline):
    """A finished dataset the pipeline loaded: clusters 0 and 1, genotypes Col-0 and pFACT, one
    gene."""
    species = load.species(cur)
    dataset_id = load.loaded(cur, pipeline, species)
    cur.execute("INSERT INTO public.scrna_clusters (dataset_id, cluster_id, ordinal) "
                "VALUES (%s, '1', 1)", (dataset_id,))
    cur.execute("INSERT INTO public.scrna_genotypes (dataset_id, name) VALUES (%s, 'pFACT')",
                (dataset_id,))
    return dataset_id


def _add_genotype_run(cur, dataset_id):
    """What the command writes for pFACT vs Col-0: the run, cluster 0 tested with one gene,
    cluster 1 not tested."""
    cur.execute(
        "INSERT INTO public.scrna_de_runs (dataset_id, source, status, method, params, "
        "params_hash, completed_at) VALUES (%s, 'batch', 'complete', %s, %s, %s, now()) "
        "RETURNING id",
        (dataset_id, METHOD, Jsonb({"groupby": "cluster"}), HASH),
    )
    run_id = cur.fetchone()[0]
    ids = []
    for cluster, tested, n_tested, n1, n2 in (("0", True, 1, 181, 56), ("1", False, 0, 28, 11)):
        cur.execute(
            "INSERT INTO public.scrna_de (dataset_id, run_id, cluster_id, contrast, group1, "
            "group2, n_group1, n_group2, group_kind, method, params_hash, tested, n_genes_tested) "
            "VALUES (%s, %s, %s, 'pFACT_vs_Col-0', 'pFACT', 'Col-0', %s, %s, 'genotype', %s, %s, "
            "%s, %s) RETURNING id",
            (dataset_id, run_id, cluster, n1, n2, METHOD, HASH, tested, n_tested),
        )
        ids.append(cur.fetchone()[0])
    cur.execute("SELECT id FROM public.scrna_genes WHERE dataset_id = %s", (dataset_id,))
    gene = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO public.scrna_de_genes (de_id, dataset_id, gene_id, log2fc, pvalue, fdr, "
        "pct_1, pct_2) VALUES (%s, %s, %s, -1.18, 2.9e-39, 4.0e-35, 0.90, 0.86)",
        (ids[0], dataset_id, gene),
    )
    return run_id


def _genotype_rows(cur, dataset_id):
    """Genotype comparisons of complete runs, as the DE tab and scrna_de select them."""
    cur.execute(
        "SELECT d.cluster_id, d.contrast, d.group1, d.group2, d.tested, "
        "(SELECT count(*) FROM public.scrna_de_genes g WHERE g.de_id = d.id) "
        "FROM public.scrna_de d JOIN public.scrna_de_runs r ON r.id = d.run_id "
        "WHERE d.dataset_id = %s AND r.status = 'complete' AND d.group_kind = 'genotype' "
        "ORDER BY d.cluster_id",
        (dataset_id,),
    )
    return cur.fetchall()


EXPECTED = [("0", "pFACT_vs_Col-0", "pFACT", "Col-0", True, 1),
            ("1", "pFACT_vs_Col-0", "pFACT", "Col-0", False, 0)]


def test_a_writer_adds_a_genotype_run_to_a_finished_dataset(cur, dataset):
    load.sign_in(cur, load.user(cur), role="bloom_writer")
    _add_genotype_run(cur, dataset)
    assert _genotype_rows(cur, dataset) == EXPECTED


@pytest.mark.parametrize("reader", ["bloom_user", "bloom_agent"])
def test_the_website_and_claude_read_it_back(cur, dataset, reader):
    load.sign_in(cur, load.user(cur), role="bloom_writer")
    _add_genotype_run(cur, dataset)
    cur.execute("RESET ROLE")
    load.sign_in(cur, load.user(cur), role=reader)
    assert _genotype_rows(cur, dataset) == EXPECTED


def test_the_pipeline_still_cant_add_de_to_a_finished_dataset(cur, pipeline, dataset):
    load.sign_in(cur, pipeline)
    load.refused(cur, "INSERT INTO public.scrna_de_runs (dataset_id, source, status, method, "
                 "params_hash, completed_at) VALUES (%s, 'batch', 'complete', 'm', 'h', now())",
                 (dataset,), error=psycopg.errors.InsufficientPrivilege)

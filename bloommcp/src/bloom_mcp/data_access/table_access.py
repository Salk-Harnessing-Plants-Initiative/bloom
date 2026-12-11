"""Which tables and columns bloommcp's data tools may read.

An allow-list: a table not named here is invisible to Claude even if bloom_agent can read it.
tests/integration/test_bloommcp_data_tools.py fails when a database table is in
neither list, so a new table is classified on purpose.
"""

from __future__ import annotations

import re
from typing import Any

# Chat and usage internals, protein embedding vectors (thousands of numbers per row), and
# tables holding staff emails Claude has no use for yet (RhizoVision),
# and cyl_scan_traits: every run's values with no trait name or latest flag, read through its
# views instead.
EXCLUDED_TABLES = frozenset(
    {
        "bloommcp_usage",
        "chat_threads",
        "checkpoint_blobs",
        "checkpoint_migrations",
        "checkpoint_writes",
        "checkpoints",
        "cyl_dataset_traits",
        "cyl_experiment_trait_count_changes",
        "cyl_scan_traits",
        "protein_embeddings_esm2",
        "protein_embeddings_esm3",
        "rhizovision_accessions",
        "rhizovision_experiments",
        "rhizovision_images",
        "rhizovision_results",
        "rhizovision_settings",
    }
)

READABLE_TABLES = frozenset(
    {
        "accessions",
        "arabidopsis_accessions",
        "assemblies",
        "cyl_accession_sample_counts",
        "cyl_camera_settings",
        "cyl_dataset_trait_names",
        "cyl_datasets",
        "cyl_experiment_accessions",
        "cyl_experiment_trait_counts",
        "cyl_experiments",
        "cyl_image_traits",
        "cyl_images",
        "cyl_pipeline_run_experiments",
        "cyl_pipeline_run_scans",
        "cyl_pipeline_run_workflows",
        "cyl_pipeline_runs",
        "cyl_plant_metadata",
        "cyl_plant_search",
        "cyl_plants",
        "cyl_plants_extended",
        "cyl_plants_metadata",
        "cyl_qc_codes",
        "cyl_qc_set_codes",
        "cyl_qc_sets",
        "cyl_scan_intermediates",
        "cyl_scan_latest_source",
        "cyl_scan_timeline",
        "cyl_scan_trait_names",
        "cyl_scan_traits_latest",
        "cyl_scan_traits_source",
        "cyl_scan_videos",
        "cyl_scanners",
        "cyl_scans",
        "cyl_scans_extended",
        "cyl_scientists",
        "cyl_trait_by_experiment_wave",
        "cyl_trait_sources",
        "cyl_traits",
        "cyl_video_jobs",
        "cyl_wave_timeline",
        "cyl_waves",
        "gene_candidate_scientists",
        "gene_candidate_support",
        "gene_candidates",
        "experiment_progress_logs",
        "gene_orthologs",
        "gene_patents",
        "gene_progress_notes",
        "genes",
        "genome_annotation_builds",
        "genome_browser_builds",
        "genome_browser_genes",
        "genome_reference_versions",
        "genome_references",
        "genome_variant_samples",
        "genome_variant_sets",
        "gravi_experiments",
        "gravi_images",
        "gravi_plate_video_jobs",
        "gravi_plate_videos",
        "gravi_scan_metadata_accession",
        "gravi_scan_metadata_section_plants",
        "gravi_scan_metadata_sections",
        "gravi_scan_sessions",
        "gravi_scan_timeline",
        "gravi_scanners",
        "gravi_scans",
        "gravi_scans_extended",
        "ortho_gene_id_map",
        "orthogroup_runs",
        "orthogroups",
        "people",
        "phenotypers",
        "plate_plant_traits_list",
        "plates_exp",
        "plates_scan_trait",
        "plates_source_table",
        "plates_trait_source",
        "protein_embedding_models",
        "protein_embedding_runs",
        "proteins",
        "recent_experiments_by_cyl_scanner",
        "recent_phenotypes_by_plate_scanner",
        "rnaseq_references",
        "rnaseq_runs",
        "rnaseq_samples",
        "scrna_cells",
        "scrna_cluster_neighbors",
        "scrna_cluster_stats",
        "scrna_clusters",
        "scrna_counts",
        "scrna_datasets",
        "scrna_de",
        "scrna_de_genes",
        "scrna_de_runs",
        "scrna_embedding_dataset_members",
        "scrna_embedding_labels",
        "scrna_embedding_points",
        "scrna_embeddings",
        "scrna_enrichment_runs",
        "scrna_genes",
        "scrna_genotypes",
        "species",
        "translation_candidates",
        "translation_lines",
        "translation_project_users",
        "translation_projects",
    }
)

# Never selected, filtered or ordered on: emails, including who wrote a progress log; the
# video queues' renderer error text and
# queue plumbing, which bloom_agent has no grant on anyway; and the pipeline runs' raw error
# text and pod names (internal hosts, roles and paths). A run's status still shows.
HIDDEN_COLUMNS: dict[str, frozenset[str]] = {
    "people": frozenset({"email"}),
    "experiment_progress_logs": frozenset({"user_email"}),
    "phenotypers": frozenset({"email"}),
    "cyl_scientists": frozenset({"email"}),
    "cyl_video_jobs": frozenset({"error_message", "msg_id", "reads"}),
    "gravi_plate_video_jobs": frozenset({"error_message", "msg_id", "reads"}),
    "cyl_pipeline_runs": frozenset({"error_message"}),
    "cyl_pipeline_run_scans": frozenset({"error_message"}),
    "scrna_de_runs": frozenset({"error_message"}),
    "rnaseq_runs": frozenset({"message", "step_pods"}),
}

# The unique key each read is sorted by, so pages never overlap or skip rows, in the order of
# the index behind it so the database walks that index. Default ("id",): every other readable
# table's primary key is `id`. Views have no key; theirs come from the table each row maps to.
PAGING_KEYS: dict[str, tuple[str, ...]] = {
    # Tables whose primary key isn't `id`.
    "cyl_experiment_trait_counts": ("experiment_id",),
    "cyl_pipeline_run_workflows": ("run_id", "argo_workflow_name"),
    "cyl_qc_set_codes": ("set_id", "code_id"),
    "cyl_scan_latest_source": ("scan_id",),
    "gene_candidate_scientists": ("id", "gene_candidate_id", "scientist_id"),
    "gene_candidate_support": ("primary_key",),
    "gene_candidates": ("gene",),
    "gene_orthologs": ("gene_x", "gene_y"),
    "gene_patents": ("primary_key",),
    "gene_progress_notes": ("primary_key",),
    "genes": ("gene_id",),
    "genome_browser_genes": ("browser_build_id", "gene_id"),
    "genome_variant_samples": ("variant_set_id", "sample_name"),
    "orthogroups": ("run_id", "protein_uid", "orthogroup"),
    "protein_embedding_models": ("model_id",),
    "proteins": ("uid",),
    "scrna_cluster_neighbors": ("dataset_id", "cluster_id", "neighbor_cluster_id"),
    "scrna_cluster_stats": ("dataset_id", "cluster_id"),
    "scrna_embedding_dataset_members": ("embedding_id", "dataset_id"),
    "scrna_embedding_labels": ("embedding_id", "key"),
    "scrna_embedding_points": ("embedding_id", "ordinal"),
    # Views: one row per scan or plant.
    "cyl_scans_extended": ("scan_id",),
    "cyl_plants_extended": ("plant_id",),
    "cyl_plant_search": ("plant_id",),
    "gravi_scans_extended": ("scan_id",),
    # Views over cyl_scan_traits, in its unique (scan_id, source_id, trait_id) index order;
    # `value` breaks ties between old rows whose source or trait is unset.
    "cyl_scan_traits_source": ("scan_id", "source_id", "trait_id", "value"),
    "cyl_scan_traits_latest": ("scan_id", "source_id", "trait_id", "value"),
    # Grouped or distinct views: their grouping columns.
    "cyl_accession_sample_counts": ("species_id", "accession_id"),
    "cyl_dataset_trait_names": ("dataset_id", "trait_name"),
    "cyl_experiment_accessions": ("experiment_id", "accession_id"),
    "cyl_pipeline_run_experiments": ("run_id", "experiment_id"),
    "cyl_scan_timeline": ("date_scanned",),
    "cyl_scan_trait_names": ("name",),
    "cyl_trait_by_experiment_wave": ("wave_id", "trait_name"),
    "cyl_wave_timeline": (
        "date_scanned",
        "experiment_name",
        "wave_number",
        "species_name",
    ),
    "gravi_scan_timeline": (
        "date_scanned",
        "experiment_name",
        "wave_number",
        "species_name",
    ),
    "recent_experiments_by_cyl_scanner": ("scanner_id", "rank_on_scanner"),
    "recent_phenotypes_by_plate_scanner": ("scanner_id", "rank_on_scanner"),
}

# Readable with email addresses replaced: the gene candidate logs record the email of
# whoever changed a status, and typed text, links, images or tags can hold one.
_CANDIDATE_TEXT = frozenset(
    {
        "status_logs",
        "legacy_progress_logs_jsonb",
        "evidence_description",
        "experiment_plans_and_progress",
    }
)
_PROGRESS_LOG_TEXT = frozenset({"message", "links", "images", "tags"})
EMAIL_REDACTED_COLUMNS: dict[str, frozenset[str]] = {
    "gene_candidates": _CANDIDATE_TEXT,
    "experiment_progress_logs": _PROGRESS_LOG_TEXT,
}
# Never filtered or ordered on: a filter could test for an address the reply hides.
UNFILTERABLE_COLUMNS: dict[str, frozenset[str]] = {
    "gene_candidates": _CANDIDATE_TEXT,
    "experiment_progress_logs": _PROGRESS_LOG_TEXT,
}
EMAIL_HIDDEN = "[email hidden]"
# \w covers accented letters; ' and ’ appear in names like o'brien. The lookbehind starts a
# match only at the start of an address name, so long text without one stays fast.
_EMAIL = re.compile(r"(?<![\w.%+'’-])[\w.%+'’-]+@[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}")

# When the planner guesses at least this many matching rows, a count is its estimate, not exact.
LARGE_COUNT_ROWS = 200_000


def is_readable(table: str) -> bool:
    return table in READABLE_TABLES


def visible_columns(table: str, columns: list[str]) -> list[str]:
    hidden = HIDDEN_COLUMNS.get(table, frozenset())
    return [c for c in columns if c not in hidden]


def unfilterable_columns(table: str) -> frozenset[str]:
    return UNFILTERABLE_COLUMNS.get(table, frozenset())


def redacted_columns(table: str) -> frozenset[str]:
    return EMAIL_REDACTED_COLUMNS.get(table, frozenset())


def redact_emails(value: Any) -> Any:
    """A copy of `value` with every email address in its strings and keys replaced."""
    if isinstance(value, str):
        return _EMAIL.sub(EMAIL_HIDDEN, value)
    if isinstance(value, list):
        return [redact_emails(v) for v in value]
    if isinstance(value, dict):
        return {redact_emails(k): redact_emails(v) for k, v in value.items()}
    return value


def paging_key(table: str) -> tuple[str, ...]:
    return PAGING_KEYS.get(table, ("id",))

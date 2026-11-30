"""Composition seam: the injected persistence ports for the tools layer.

Tools depend on :func:`reader` / :func:`store` here — never on Supabase or
``AnalysisDir`` directly. Defaults to the Supabase
adapters; :func:`configure` swaps them at server boot or in tests. This module
is the one place that knows the concrete adapters (the composition root).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from bloom_mcp.contract import Provenance
from bloom_mcp.data_access import (
    ExperimentReader,
    ExperimentReadError,
    RawSourced,
    SupabaseReader,
)
from bloom_mcp.data_access.file_ports import FileReader
from bloom_mcp.data_access.recipe_notes import load_note
from bloom_mcp.data_access.file_reader import StorageFileReader
from bloom_mcp.data_access.table_ports import BloomDataReader
from bloom_mcp.data_access.table_reader import PostgrestTableReader
from bloom_mcp.result_store import ResultStore, RunHandle, SupabaseResultStore

_reader: ExperimentReader = SupabaseReader()
_store: ResultStore = SupabaseResultStore()
_table_reader: BloomDataReader = PostgrestTableReader()
_file_reader: FileReader = StorageFileReader()


def configure(
    *,
    reader: Optional[ExperimentReader] = None,
    store: Optional[ResultStore] = None,
    table_reader: Optional[BloomDataReader] = None,
    file_reader: Optional[FileReader] = None,
) -> None:
    """Inject concrete adapters (server boot / tests). Unset args keep current."""
    global _reader, _store, _table_reader, _file_reader
    if reader is not None:
        _reader = reader
    if store is not None:
        _store = store
    if table_reader is not None:
        _table_reader = table_reader
    if file_reader is not None:
        _file_reader = file_reader


def reader() -> ExperimentReader:
    """The injected experiment reader."""
    return _reader


def store() -> ResultStore:
    """The injected result store."""
    return _store


def table_reader() -> BloomDataReader:
    """The injected table reader for the bloom_data tools."""
    return _table_reader


def file_reader() -> FileReader:
    """The injected stored-file reader for read_file."""
    return _file_reader


def raw_source_for(filename: str) -> Optional[Path]:
    """The active reader's on-disk raw source CSV for ``filename``, or ``None``.

    Provenance sourcing routes through the reader so the active adapter's input
    root is honoured (e.g. a custom ``BLOOM_EXPERIMENT_LOCAL_ROOT``) rather than a
    hard-coded ``TRAITS_DIR``. Adapters that expose a concrete on-disk input
    satisfy :class:`RawSourced`; a path-less adapter yields ``None`` so the run
    records no input hash rather than a fabricated path. Shared by
    :func:`start_run` and the ``qc_clean`` producer, which self-stamps provenance.
    """
    return (
        _reader.raw_source_path(filename) if isinstance(_reader, RawSourced) else None
    )


def load_frame(
    filename: str,
    *,
    source_id: Optional[int] = None,
    run_id: Optional[str] = None,
    recipe_key: Optional[str] = None,
    plant_age_days: Optional[int] = None,
) -> tuple:
    """Legacy 4-tuple read adapter for the discovery + workflow tools.

    Returns ``(df, trait_cols, config, source)`` on success, or
    ``(None, None, None, error_message)`` when the experiment cannot be loaded —
    preserving the 4-tuple contract the tools were written against. ``config``
    additionally carries ``resolved_source_id`` and ``recipe_note`` (both ``None``
    when not applicable) — read from the SAME ``ExperimentFrame`` resolution
    already performed here, so a caller never re-queries what the read used.

    ``source_id``/``run_id`` optionally pin a specific raw DB source (#626). A
    pin only ever means anything against the raw tier, and this seam has no
    other way to request it, so a non-``None`` pin forces ``version="raw"``
    — otherwise a pin on any experiment that already has a cleaned version
    would spuriously raise ``AmbiguousSourceSelectionError`` even though the
    caller gave only one selector.
    """
    pinned = any(p is not None for p in (source_id, run_id, recipe_key, plant_age_days))
    version = "raw" if pinned else "latest"
    try:
        frame = _reader.load_experiment(
            filename,
            version=version,
            source_id=source_id,
            run_id=run_id,
            recipe_key=recipe_key,
            plant_age_days=plant_age_days,
        )
    except ExperimentReadError as exc:
        return None, None, None, str(exc)
    config = {
        "trait_cols": frame.trait_cols,
        "metadata_cols": frame.metadata_cols,
        "genotype_col": frame.genotype_col,
        "replicate_col": frame.replicate_col,
        "sample_id_col": frame.sample_id_col,
        "resolved_source_id": (
            frame.resolved_source.source_id if frame.resolved_source else None
        ),
        # The read's own note, then the frame's (e.g. a pre-recipe cleaned version).
        "recipe_note": " ".join(filter(None, [load_note(frame.recipe), *frame.notes]))
        or None,
    }
    return frame.df, frame.trait_cols, config, frame.source


def start_run(
    filename: str,
    tool_class: str,
    tool_name: str,
    params: dict,
    *,
    user_label: Optional[str] = None,
    seed: Optional[int] = None,
) -> RunHandle:
    """Stamp a :class:`Provenance` and open a run on the injected store.

    Write outputs into the returned handle's ``staging_dir``, then
    ``store().commit(run, outputs)``.
    """
    # Source-CSV provenance goes through the active reader so the local adapter's
    # input root is honoured rather than a hard-coded TRAITS_DIR (see
    # ``raw_source_for``). A path-less adapter yields None and the run records no
    # input hash (source_csv=None) rather than a fabricated path.
    #
    # No ``source=`` (SourceInfo) is recorded here: unlike the producer tools,
    # which pass their own already-loaded ``ExperimentFrame.resolved_source``,
    # this helper has no frame to draw one from. A fresh, independent
    # ``resolve_source(filename)`` call here would reintroduce the exact
    # re-resolution race bloom#551 eliminated everywhere else — the source
    # actually backing the caller's data can advance between that resolution
    # and this call. A future caller that needs source provenance should pass
    # its own frame's ``resolved_source`` through, the same way the producer
    # tools do.
    src = raw_source_for(filename)
    provenance = Provenance.stamp(tool=tool_name, params=params, seed=seed)
    return _store.create_run(
        experiment=filename,
        tool_class=tool_class,
        provenance=provenance,
        user_label=user_label,
        source_csv=src,
    )

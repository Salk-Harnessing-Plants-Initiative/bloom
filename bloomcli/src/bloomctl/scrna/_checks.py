"""The refusals a dataset load makes before it writes, shared by `plan` and the load itself.

Each raises LoadError naming what is wrong; none writes.
"""

from __future__ import annotations

import shlex
from collections import Counter

from ._text import listed, visible
from ._writer import LoadError, Writer, dataset_name_ok, next_name, read_all

# Options that label the cells, recorded with the dataset when labels are added.
LABEL_KEYS = ("source_column", "genotype_column", "control", "constructs", "facets")

# The options a resumed load must share with the load it continues.
OPTION_KEYS = ("annotation", "sample_column", "umap_key", "expression_units", *LABEL_KEYS)

# Rows written once a dataset is finished. On an unfinished one they mean something went wrong.
LATER_TABLES = (
    ("scrna_cluster_stats", "per-cluster statistics"),
    ("scrna_cluster_neighbors", "neighbour rows"),
    ("scrna_de", "differential expression rows"),
)

# Where a dataset records the RNA-seq run that loads it (--run-id), so the run is linked to it.
RUN_ID_KEY = "rnaseq_run_id"

# Where a dataset records the combine attempt that loads it (--group-attempt).
GROUP_ATTEMPT_KEY = "rnaseq_group_attempt"

# Where a dataset records where its data came from, and the values a load may give.
SOURCE_KEY = "source"
SOURCE_VALUES = ("origin", "accession", "citation")

# The option each recorded load option came from, for messages.
FLAGS = {
    "annotation": "--annotation", "sample_column": "--sample-column", "umap_key": "--umap-key",
    "expression_units": "--expression-units", "source_column": "--source-column",
    "genotype_column": "--genotype-column", "control": "--control", "constructs": "--construct",
    "facets": "--facet",
}

def taken(found: dict) -> str:
    """What to do about a loaded dataset that already has this name: load under a new one."""
    name = (found.get("name") or "").strip()
    return (f"{visible(name)!r} is already loaded as dataset {found['id']}, and a loaded "
            f"dataset is not replaced. To load this file, give it a new name, e.g. "
            f"--name {visible(next_name(name))!r} --create")


def species_text(species_id: int, species: str | None) -> str:
    return visible(species) if species else f"species {species_id}"


def check_registration(
    name: str, species_id: int, create: bool, species: str | None = None
) -> None:
    if not create:
        raise LoadError(
            f"no dataset named {name!r} for {species_text(species_id, species)}. Pass --create "
            "to register a new one; without it a mistyped name would load a second copy"
        )
    if not dataset_name_ok(name):
        raise LoadError(
            f"{name!r} cannot be part of a storage path; use letters, digits, spaces, '.', "
            "'_' and '-'"
        )


def check_columns(cells: dict) -> None:
    n = cells["n_cells"]
    for key in ("x", "y", "labels", "samples", "barcodes", "genotypes", "facets"):
        if cells.get(key) is not None and len(cells[key]) != n:
            raise LoadError(f"{key} holds {len(cells[key])} values for {n} cells")


def counts_pending(found: dict) -> bool:
    """A finished dataset taken back to unfinished while the counts it was missing are added."""
    return bool((found.get("metadata") or {}).get("counts_pending"))


def check_resume(found: dict, source_checksum: str, options: dict) -> str:
    """'resumed' or 'already loaded', or refuse."""
    dataset_id, stored = found["id"], found.get("source_checksum")
    if not stored:
        raise LoadError(
            f"dataset {dataset_id} records no source file, so this load cannot tell whether "
            f"it is the same one. {taken(found)}"
        )
    if found.get("ingested_at") or counts_pending(found):
        if stored == source_checksum:
            return "already loaded"
        raise LoadError(
            f"dataset {dataset_id} was loaded from a file with checksum {stored}; this "
            f"file's is {source_checksum}. {taken(found)}"
        )
    if stored != source_checksum:
        raise LoadError(
            f"dataset {dataset_id} was started from a file with checksum {stored}; this "
            f"file's is {source_checksum}. Resume it with the same file"
        )
    started = (found.get("metadata") or {}).get("load_options") or {}
    changed = [f"{FLAGS[k]} was {_shown(started.get(k))}, now {_shown(options.get(k))}"
               for k in OPTION_KEYS if not _same(k, started.get(k), options.get(k))]
    if changed:
        raise LoadError(
            f"dataset {dataset_id} was started with other options: {'; '.join(changed)}. "
            "Resume it with the same options"
        )
    return "resumed"


def check_nothing_to_add(found: dict, options: dict) -> None:
    """A rerun on a dataset already loaded from this file has to ask for what it holds.

    The same command again is "already loaded". A new --facet or another --annotation would
    otherwise report that too and quietly write nothing.
    """
    dataset_id = found["id"]
    metadata = found.get("metadata") or {}
    started = metadata.get("load_options") or {}
    new = [FLAGS[k] for k in LABEL_KEYS
           if options.get(k) and not _same(k, started.get(k), options.get(k))]
    if new:
        raise LoadError(
            f"dataset {dataset_id} is already loaded from this file, so {', '.join(new)} "
            "would not be written. Pass --add-labels to add them to its cells"
        )
    stored = (metadata.get("load_options") or {}).get("annotation") or metadata.get(
        "cell_type_column")
    if stored and stored != options["annotation"]:
        raise LoadError(
            f"dataset {dataset_id} was loaded with --annotation {visible(stored)}, not "
            f"{visible(options['annotation'])}. {taken(found)}"
        )


def check_catalogue(writer: Writer, dataset_id: int, cells: dict) -> bool:
    """Whether the catalogue is already stored; a stored one that differs is refused."""
    stored, wanted = stored_catalogue(writer, dataset_id), wanted_catalogue(cells)
    if stored and stored != wanted:
        def show(m):
            return listed(f"{k}={v}" for k, v in sorted(m.items(), key=lambda kv: kv[1]))
        raise LoadError(
            f"dataset {dataset_id} holds the cell types {show(stored)}; the file has "
            f"{show(wanted)}"
        )
    return bool(stored)


def check_nothing_later(writer: Writer, dataset_id: int, de_hash: str | None = None) -> None:
    """Refuse to continue a load whose dataset already holds rows a load never writes. A load
    with DE (`de_hash`, its run's params_hash) writes DE rows and cluster statistics itself,
    so its own run's rows, and the statistics, are allowed."""
    own = _own_de_runs(writer, dataset_id, de_hash) if de_hash else None
    found = [what for table, what in LATER_TABLES if _later_rows(writer, table, dataset_id, own)]
    if found:
        raise LoadError(
            f"dataset {dataset_id} has unfinished cells but already has "
            f"{' and '.join(found)}; an admin has to look at it"
        )


def _own_de_runs(writer: Writer, dataset_id: int, de_hash: str) -> list[int]:
    return [r["id"] for r in writer.read(
        lambda c: c.table("scrna_de_runs").select("id").eq("dataset_id", dataset_id)
        .eq("params_hash", de_hash).execute().data)]


def _later_rows(writer: Writer, table: str, dataset_id: int, own: list[int] | None) -> bool:
    """Whether `table` has rows for the dataset that the load (with DE runs `own`) didn't write."""
    if own is not None and table == "scrna_cluster_stats":
        return False
    if own is not None and table == "scrna_de":
        # A dataset has one comparison per cluster at most per run, so all of them are read.
        rows = writer.read(lambda c: c.table(table).select("run_id")
                           .eq("dataset_id", dataset_id).execute().data)
        return any(r.get("run_id") not in own for r in rows)
    return bool(writer.read(lambda c: c.table(table).select("dataset_id")
                            .eq("dataset_id", dataset_id).limit(1).execute().data))


def check_labelled_dataset(
    writer: Writer, found: dict | None, name: str, species_id: int, cells: dict,
    source_checksum: str, species: str | None = None,
) -> None:
    """Labels go only on a finished dataset loaded from this file, holding these cells."""
    if found is None:
        raise LoadError(f"no dataset named {name!r} for {species_text(species_id, species)}; "
                        "load its cells first")
    dataset_id = found["id"]
    if not found.get("ingested_at"):
        raise LoadError(f"dataset {dataset_id}'s cells are not finished; finish loading them "
                        "before adding labels")
    if not found.get("source_checksum"):
        raise LoadError(f"dataset {dataset_id} records no source file, so labels from this file "
                        f"cannot be paired to its cells. {taken(found)}")
    if found.get("source_checksum") != source_checksum:
        raise LoadError(
            f"dataset {dataset_id} was loaded from a file with checksum "
            f"{found.get('source_checksum')}; this file's is {source_checksum}. Labels are "
            "paired to cells by position, so they have to come from the same file"
        )
    check_same_cells(writer, dataset_id, cells)


def check_same_cells(writer: Writer, dataset_id: int, cells: dict) -> None:
    """The stored cells have to be the file's, in the file's order, and so do the cell types."""
    stored = [r["barcode"] for r in read_all(
        writer, "scrna_cells", "cell_number,barcode",
        filters=[("eq", "dataset_id", dataset_id)], order="cell_number")]
    if stored != cells["barcodes"]:
        where = next((i for i, (a, b) in enumerate(zip(stored, cells["barcodes"])) if a != b),
                     min(len(stored), len(cells["barcodes"])))
        raise LoadError(
            f"dataset {dataset_id} does not hold these cells in this order: they first "
            f"differ at cell {where} ({len(stored)} stored, {len(cells['barcodes'])} in the "
            "file)"
        )
    if stored_catalogue(writer, dataset_id) != wanted_catalogue(cells):
        raise LoadError(f"dataset {dataset_id}'s stored cell types differ from the file's")


def stored_catalogue(writer: Writer, dataset_id: int) -> dict[str, int]:
    return {r["cluster_id"]: r["ordinal"] for r in read_all(
        writer, "scrna_clusters", "cluster_id,ordinal",
        filters=[("eq", "dataset_id", dataset_id)])}


def wanted_catalogue(cells: dict) -> dict[str, int]:
    return {level: i for i, level in enumerate(cells["levels"])}


def check_numbers(dataset_id: int, numbers: list[int], n: int, *, complete: bool) -> None:
    """Every stored cell_number in 0 … n−1 and each once; with ``complete``, all of them."""
    seen = Counter(numbers)
    problems = []
    repeated = sorted(k for k, v in seen.items() if v > 1)
    outside = sorted(k for k in seen if not 0 <= k < n)
    if repeated:
        problems.append(f"{len(repeated)} cell numbers repeated (e.g. {repeated[:3]})")
    if outside:
        problems.append(f"{len(outside)} outside 0–{n - 1} (e.g. {outside[:3]})")
    if complete and len(seen) - len(outside) != n:
        problems.append(f"{n - (len(seen) - len(outside))} of {n} cells missing")
    if problems:
        raise LoadError(
            f"dataset {dataset_id} stores {'; '.join(problems)}. It is not finished; an admin "
            "has to look at it"
        )


def _same(key: str, started, now) -> bool:
    """Recorded and given options agree; the order --facet was given in does not matter."""
    if key == "facets":
        return sorted(started or []) == sorted(now or [])
    return started == now


def _shown(value) -> str:
    if value is None or value == [] or value == {}:
        return "not given"
    if isinstance(value, list):
        return listed(value)
    if isinstance(value, dict):
        return listed(f"{k}={v}" for k, v in value.items())
    return visible(str(value))


def check_recorded(found: dict, run_id: int | None, source: dict | None,
                   group_attempt: int | None) -> None:
    """Refuse a dataset recorded for another run, combine attempt or source."""
    check_run(found, run_id)
    check_group_attempt(found, group_attempt)
    check_source(found, source)


def check_run(found: dict, run_id: int | None) -> None:
    """For a load made for an RNA-seq run, refuse a dataset another run, or a person, started."""
    _check_started_for(found, RUN_ID_KEY, run_id, "run")


def check_group_attempt(found: dict, attempt: int | None) -> None:
    """For a load made for a combine attempt, refuse a dataset another attempt, or a person,
    started."""
    _check_started_for(found, GROUP_ATTEMPT_KEY, attempt, "combine attempt")


def _check_started_for(found: dict, key: str, wanted: int | None, noun: str) -> None:
    if wanted is None:
        return
    recorded = (found.get("metadata") or {}).get(key)
    if recorded != wanted:
        started = f"for {noun} {recorded}" if recorded is not None else f"outside a {noun}"
        raise LoadError(
            f"dataset {found['id']} ({visible(found.get('name') or '')!r}) was started {started}, "
            f"not {noun} {wanted}. {taken(found)}"
        )


def check_source(found: dict, source: dict | None) -> None:
    """Refuse a load whose given origin, accession or citation differ from the dataset's.

    A load never changes a recorded source, nor adds one to a registered dataset.
    """
    if not source:
        return
    recorded = (found.get("metadata") or {}).get(SOURCE_KEY) or {}
    differs = [f"{key} {_quoted(recorded.get(key))}, not {_quoted(value)}"
               for key, value in source.items() if recorded.get(key) != value]
    if not differs:
        return
    if found.get("ingested_at"):
        advice = ("A load does not change a loaded dataset's source; an admin corrects "
                  "metadata.source if it is wrong")
    else:
        flags = " ".join(f"--{key} {shlex.quote(str(recorded[key]))}"
                         for key in SOURCE_VALUES if recorded.get(key))
        advice = (f"Resume it with the values it recorded: {visible(flags)}" if flags else
                  "Resume it without --origin, --accession and --citation; a source is "
                  "recorded when a dataset is registered, and an admin adds one later")
    raise LoadError(f"dataset {found['id']} ({visible(found.get('name') or '')!r}) records "
                    f"{'; '.join(differs)}. {advice}")


def _quoted(value) -> str:
    return "none" if value is None else repr(visible(str(value)))

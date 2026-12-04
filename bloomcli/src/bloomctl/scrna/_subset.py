"""One library's cells from a downloaded dataset file, for `scrna hdf5 download --sample`."""

from __future__ import annotations

from pathlib import Path

from ._text import listed, visible

# uns blocks keyed by library in a combined dataset; a subset keeps only its library's entry.
PER_LIBRARY = ("cellranger_metrics", "qc_summary")

NOTE = ("Cells of one library from a combined dataset: clusters, UMAP and differential "
        "expression were computed on the whole combined dataset.")


class SubsetError(Exception):
    """The file holds no cells of the named library; nothing was written."""


def write_sample(src: Path, dest: Path, sample: str, column: str, dataset_id: int,
                 checksum: str) -> int:
    """Write the cells of ``src`` whose ``column`` is exactly ``sample`` to ``dest``.

    Returns how many cells were written.
    """
    import anndata

    data = anndata.read_h5ad(src)
    if column not in data.obs.columns:
        raise SubsetError(f"the dataset has no {visible(column)!r} column naming each cell's "
                          "library, so it cannot be split by library")
    libraries = data.obs[column].astype(str)
    keep = (libraries == sample).to_numpy()
    if not keep.any():
        held = listed(sorted(set(libraries)))
        raise SubsetError(f"the dataset holds no library {visible(sample)!r}; it holds: {held}")
    subset = data[keep].copy()
    for key in PER_LIBRARY:
        block = subset.uns.get(key)
        if isinstance(block, dict) and sample in block:
            subset.uns[key] = {sample: block[sample]}
    subset.uns["bloom_subset"] = {"dataset": dataset_id, "checksum": checksum,
                                  "sample": sample, "note": NOTE}
    subset.write_h5ad(dest)
    return subset.n_obs

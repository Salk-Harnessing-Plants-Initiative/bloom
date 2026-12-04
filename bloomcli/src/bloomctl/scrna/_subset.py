"""One library's cells from a downloaded dataset file, for `scrna hdf5 download --sample`.

Only the kept cells' rows of each matrix are read, so a library of a large combined dataset
needs memory for that library alone.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

from ._text import listed, visible

# uns blocks a combined dataset keys by library; a subset keeps only its library's entry.
PER_LIBRARY = ("cellranger_metrics", "qc_summary")

NOTE = ("Cells of one library: the clusters, UMAP, PCA, highly variable genes and differential "
        "expression were computed on the whole dataset. The neighbour graph was removed; run "
        "neighbours again before clustering these cells on their own.")


class SubsetError(Exception):
    """The file can't be split as asked; nothing was written."""


def write_sample(src: Path, dest: Path, sample: str, column: str, dataset_id: int,
                 checksum: str) -> int:
    """Write the cells of ``src`` whose ``column`` is ``sample`` to ``dest``; return how many."""
    import anndata
    import h5py

    try:
        with h5py.File(src, "r") as f:
            _refuse_outside_data(f)
            obs = anndata.io.read_elem(f["obs"])
            if not hasattr(obs, "columns"):
                raise ValueError("its obs is not a cell table")
            rows = _rows_of(obs, column, sample)
            parts = _read_rows(f, rows, anndata.io)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise SubsetError(f"the stored file could not be read as AnnData: {exc}") from exc
    subset = anndata.AnnData(obs=obs.iloc[rows], **parts)
    _drop_unused_categories(subset)
    libraries = set(obs[column].dropna().astype(str))
    for key in PER_LIBRARY:
        block = subset.uns.get(key)
        if isinstance(block, dict) and sample in block and set(block) <= libraries:
            subset.uns[key] = {sample: block[sample]}
    subset.uns.pop("neighbors", None)
    subset.uns["bloom_subset"] = {"dataset": dataset_id, "checksum": checksum, "sample": sample,
                                  "sample_column": column, "note": NOTE}
    subset.write_h5ad(dest)
    return subset.n_obs


def _refuse_outside_data(f) -> None:
    """Refuse a file whose data is kept in, or linked to, files outside it."""
    import h5py

    def outside(name, link) -> str | None:
        """The name, which stops the visit, when its data is outside the file."""
        if isinstance(link, h5py.ExternalLink):
            return name
        item = f[name] if isinstance(link, h5py.HardLink) else None
        if isinstance(item, h5py.Dataset) and (item.external or item.is_virtual):
            return name
        return None

    name = f.visititems_links(outside)
    if name is not None:
        raise SubsetError(f"the stored file keeps {visible(name)!r} outside itself, so it is "
                          "not read")


def _rows_of(obs, column: str, sample: str):
    """The positions of the cells whose library is ``sample``, in file order."""
    import numpy as np

    if column not in obs.columns:
        raise SubsetError(f"the dataset has no {visible(column)!r} column naming each cell's "
                          "library, so it cannot be split by library")
    values = obs[column].astype(object)
    names = values.map(lambda v: None if v is None or v != v
                       else unicodedata.normalize("NFC", str(v)))
    rows = np.flatnonzero((names == unicodedata.normalize("NFC", sample)).to_numpy())
    if not len(rows):
        held = listed(sorted(set(names.dropna()), key=str))
        raise SubsetError(f"the dataset holds no library {visible(sample)!r}; it holds: {held}")
    return rows


def _read_rows(f, rows, io) -> dict:
    """X, layers, obsm and raw cut to ``rows``; var, varm and uns whole. obsp is left out."""
    parts = {"var": io.read_elem(f["var"])}
    if "X" in f:
        parts["X"] = _cut(f["X"], rows, io)
    for key in ("layers", "obsm"):
        if key in f:
            parts[key] = {name: _cut(f[key][name], rows, io) for name in f[key]}
    for key in ("varm", "uns"):
        if key in f:
            parts[key] = io.read_elem(f[key])
    if "raw" in f:
        parts["raw"] = {"X": _cut(f["raw"]["X"], rows, io), "var": io.read_elem(f["raw"]["var"])}
    return parts


def _cut(item, rows, io):
    """An element's ``rows``, reading only those where the format allows."""
    import h5py

    if isinstance(item, h5py.Dataset):
        return item[rows]
    if item.attrs.get("encoding-type") in ("csr_matrix", "csc_matrix"):
        return io.sparse_dataset(item)[rows]
    whole = io.read_elem(item)
    return whole.iloc[rows] if hasattr(whole, "iloc") else whole[rows]


def _drop_unused_categories(data) -> None:
    """Drop categories no kept cell has, with their colours, as anndata's own subsetting does."""
    for name, values in data.obs.items():
        if not hasattr(values, "cat"):
            continue
        kept = values.cat.remove_unused_categories()
        colours = data.uns.get(f"{name}_colors")
        if colours is not None and len(colours) == len(values.cat.categories):
            positions = [list(values.cat.categories).index(c) for c in kept.cat.categories]
            data.uns[f"{name}_colors"] = [colours[i] for i in positions]
        data.obs[name] = kept

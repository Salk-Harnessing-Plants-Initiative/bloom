"""The results `bloomctl scrna de load` takes, by shape:

- each cluster against the rest (`reference = "rest"`), read as the upload's --de-key reads it;
- each cluster against one cluster (`reference` = a cluster), stored under the tested cluster;
- two genotypes within each cluster (`--genotypes GROUP1 GROUP2`): one column per cluster, as
  MYB41's de_genotype_* blocks are. Their params describe the groups in prose, so the pair is
  named on the command line and checked against that prose; the sign of log2FC follows GROUP1.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from . import _de
from ._de import REST, Comparison, Result
from ._text import listed, visible
from ._writer import LoadError


def from_block(stored: Any, key: str, annotation: str, cells: dict,
               genotypes: tuple[str, str] | None = None,
               symbols: dict[str, str] | None = None) -> Result:
    """uns[key] as one run's comparisons, by the shape its reference and `genotypes` give."""
    params = _de.block_params(stored, key)
    sizes = Counter(cells["labels"])
    reference = str(params.get("reference"))
    if genotypes is None:
        if reference == REST:
            return _de._result(stored, key, annotation, cells, symbols)
        if reference in sizes:
            return _against_cluster(stored, key, params, annotation, sizes, reference, symbols)
        raise LoadError(
            f"uns[{key!r}] compares with {visible(reference)!r}, which is neither the rest nor "
            "a cell type of the dataset; a result comparing two genotypes within each cell type "
            "needs --genotypes GROUP1 GROUP2")
    if reference == REST or reference in sizes:
        against = "the rest" if reference == REST else f"cell type {visible(reference)!r}"
        raise LoadError(
            f"uns[{key!r}] compares each cell type with {against}, not two genotypes; leave "
            "out --genotypes")
    return _within_clusters(stored, key, params, annotation, cells, sizes, genotypes, symbols)


def _against_cluster(stored: Any, key: str, params: dict, annotation: str, sizes: Counter,
                     reference: str, symbols: dict[str, str] | None) -> Result:
    groups = _de.block_groups(stored, key, params, annotation, sizes)
    comparisons = [
        Comparison(g, sizes[g], sizes[reference], _de.genes_of(stored, g, reference),
                   group2=reference)
        for g in sorted(groups) if g != reference
    ]
    method = f"{_de.method_name(params.get('method'))}-vs-cluster"
    return Result(method, params, _de.fingerprint(method, params, key=key), comparisons,
                  symbols or {}, one_vs_rest=False, shape=f"each against {visible(reference)}")


def _within_clusters(stored: Any, key: str, params: dict, annotation: str, cells: dict,
                     sizes: Counter, genotypes: tuple[str, str],
                     symbols: dict[str, str] | None) -> Result:
    first, second = genotypes
    if cells.get("genotypes") is None:
        raise LoadError("the dataset records no genotypes, so --genotypes has nothing to name")
    if first == second:
        raise LoadError("--genotypes needs two different genotypes")
    present = sorted(set(cells["genotypes"]))
    absent = [g for g in genotypes if g not in present]
    if absent:
        raise LoadError(f"--genotypes names {listed(map(repr, absent))}, which no cell has; "
                        f"the dataset's genotypes are {listed(present)}")
    _check_direction(key, params, first, second, present)
    groups = _de.block_groups(stored, key, params, annotation, sizes)
    counts = Counter(zip(cells["labels"], cells["genotypes"]))
    comparisons = [
        Comparison(g, counts[(g, first)], counts[(g, second)], _de.genes_of(stored, g),
                   group1_name=first, group2=second, kind="genotype")
        for g in sorted(groups)
    ]
    method = f"{_de.method_name(params.get('method'))}-within-cluster"
    return Result(method, params, _de.fingerprint(method, params, key=key,
                                                  genotypes=[first, second]),
                  comparisons, symbols or {}, one_vs_rest=False,
                  shape=f"each comparing {visible(first)} with {visible(second)}")


def _check_direction(key: str, params: dict, first: str, second: str,
                     present: list[str]) -> None:
    """Refuse unless the block's group names GROUP1 and its reference names GROUP2."""
    group, reference = params.get("group"), str(params.get("reference"))
    if not isinstance(group, str):
        raise LoadError(f"uns[{key!r}] doesn't describe its group (no params group), so which "
                        "genotype its fold changes follow can't be checked")
    says = f"uns[{key!r}] compares {visible(group)!r} with {visible(reference)!r}"
    for side, text in (("group", group), ("reference", reference)):
        several = _genotypes_named(text, present)
        if len(several) > 1:
            raise LoadError(f"uns[{key!r}]'s {side} {visible(text)!r} names more than one "
                            f"genotype ({listed(map(visible, several))}), so which one it is "
                            "can't be checked; each of group and reference must name one")
    named = (_genotype_named(group, present), _genotype_named(reference, present))
    if named == (second, first):
        raise LoadError(f"{says}; the order is the other way round: --genotypes "
                        f"{visible(second)} {visible(first)}")
    if named != (first, second):
        raise LoadError(f"{says}, not {visible(first)!r} with {visible(second)!r}; check "
                        "--genotypes and --key")


def _genotype_named(text: str, present: list[str]) -> str | None:
    """The one recorded genotype `text` names, or None if it names none or several."""
    named = _genotypes_named(text, present)
    return named[0] if len(named) == 1 else None


def _genotypes_named(text: str, present: list[str]) -> list[str]:
    """The recorded genotypes `text` names, leaving out any it names only inside a longer one:
    "myb41 myb53 nuclei" names "myb41 myb53", not "myb41"."""
    hits = [g for g in present if _names(text, g)]
    return [g for g in hits if not any(o != g and _names(o, g) for o in hits)]


def _names(text: str, genotype: str) -> bool:
    """Whether `text` names `genotype` as a whole word (Col-0 is not in Col-01)."""
    return re.search(rf"(?<![\w-]){re.escape(genotype)}(?![\w-])", text) is not None

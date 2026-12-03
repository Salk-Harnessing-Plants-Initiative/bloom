"""read_json — a value, or a page of keys, from one of Bloom's JSON result files."""

from __future__ import annotations

import functools
from typing import Any, Callable, TypeVar

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from bloom_mcp.contract import as_mcp_tool
from bloom_mcp.contract.errors import BloomMCPError
from bloom_mcp.data_access import genome_reads, json_files
from bloom_mcp.data_access.file_ports import FileReadError
from bloom_mcp.data_access.table_ports import Filter, Sort
from bloom_mcp.tools import _ports

from ._common import fix_request, logs_call, reports_read_errors

_TABLES = ", ".join(json_files.JSON_TABLES)
_R = TypeVar("_R")
NOTE = (
    "Values over 100,000 characters are described (type, size, first keys) instead of "
    "returned: read deeper with a longer key, or list keys a page at a time."
)


class ReadJsonParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: str = Field(description=f"The table whose row names the file: {_TABLES}.")
    id: StrictInt = Field(ge=1, description="The row's id.")
    key: list[str] = Field(
        default=[],
        max_length=20,
        description='Path into the file, one key per step (keys may hold "." or ":"), '
        'e.g. ["genes", "AT4G28110"] or ["terms", "GO:0010345"]; a list index as a '
        "number in a string. Empty: the whole file, if small enough.",
    )
    list_keys: bool = Field(
        default=False,
        description="Return the keys of the value at `key`, a page at a time.",
    )
    cursor: str | None = Field(
        default=None, description="From the previous page's next_cursor."
    )


class ReadJsonResult(BaseModel):
    table: str
    id: int
    genome: str | None = Field(
        default=None, description="The genome version the file belongs to."
    )
    key: list[str]
    value: Any = None
    described: dict[str, Any] | None = None
    keys: list[str] | None = None
    next_cursor: str | None = None
    note: str = NOTE


def reports_json_errors(func: Callable[..., _R]) -> Callable[..., _R]:
    """Turn a file failure into a plain message; goes under @as_mcp_tool."""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> _R:
        try:
            return func(*args, **kwargs)
        except (json_files.JsonFileProblem, FileReadError) as exc:
            detail = (
                str(exc)
                if isinstance(exc, json_files.JsonFileProblem)
                else "The file couldn't be read."
            )
            raise BloomMCPError(
                code="tool_error",
                message=detail,
                remedy="Tell the user the Bloom team can look into it.",
            ) from None

    return wrapper


@as_mcp_tool(input_model=ReadJsonParams, output_model=ReadJsonResult)
@logs_call
@reports_read_errors
@reports_json_errors
def read_json(params: ReadJsonParams) -> ReadJsonResult:
    """Read part of one of Bloom's JSON result files by key, e.g. one gene's entry in a
    genome annotation build (genome_annotation_builds: keys genes.<gene_id> with name,
    description and term ids, and terms.<term_id> with kind and name). Large values are
    described instead of returned; list_keys pages through a mapping's keys."""
    source = json_files.JSON_TABLES.get(params.table)
    if source is None:
        raise fix_request(
            f"read_json reads files from {_TABLES}, not '{params.table}'.",
            "Read that table's rows with query_table instead.",
        )
    columns = ["id", source.path_column, source.sha_column, source.bytes_column]
    if source.version_column:
        columns.append(source.version_column)
    rows = _ports.table_reader().select(
        params.table,
        columns,
        [Filter("id", "eq", params.id), Filter("status", "eq", source.ready_status)],
        [Sort("id")],
        1,
        0,
    )
    if not rows:
        raise fix_request(
            f"{params.table} has no ready row with id {params.id}.",
            f"Find ready rows with query_table on {params.table}.",
        )
    document = json_files.load(params.table, rows[0], _ports.file_reader())
    try:
        value = json_files.at(document, params.key)
    except KeyError as exc:
        raise fix_request(
            f"The file has no {list(exc.args[0])}.",
            "Ask with a shorter key and list_keys to see what's there.",
        ) from None
    result = ReadJsonResult(table=params.table, id=params.id, key=params.key)
    if source.version_column:
        result.genome = genome_reads.version_label(
            _ports.table_reader(), rows[0][source.version_column]
        )
    if params.list_keys:
        try:
            result.keys, result.next_cursor = json_files.page_of_keys(
                value, params.cursor, json_files.MAX_KEYS_PER_PAGE
            )
        except TypeError as exc:
            raise fix_request(
                f"The value at this key is a {exc.args[0]}, not a mapping with keys.",
                "Drop list_keys to read it.",
            ) from None
    elif json_files.fits(value):
        result.value = value
    else:
        result.described = json_files.describe(value)
    return result

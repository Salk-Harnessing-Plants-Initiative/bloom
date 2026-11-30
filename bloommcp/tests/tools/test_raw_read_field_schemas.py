"""Every registered tool that takes recipe_key / plant_age_days checks them at input."""

from __future__ import annotations

import asyncio

from bloom_mcp.tools._raw_read_fields import RECIPE_KEY_PATTERN


async def _input_schemas() -> dict[str, dict]:
    from fastmcp import Client

    import bloom_mcp.server as server

    async with Client(server.mcp) as client:
        tools = await client.list_tools()
    return {t.name: t.inputSchema for t in tools}


def _field_schemas(schema: dict, field: str) -> list[dict]:
    """Every property named ``field``, at any depth, with ``$ref``s resolved."""
    defs = schema.get("$defs", {})
    found: list[dict] = []

    def resolve(node):
        while isinstance(node, dict) and "$ref" in node:
            node = defs[node["$ref"].rsplit("/", 1)[-1]]
        return node

    def walk(node):
        node = resolve(node)
        if isinstance(node, dict):
            for name, prop in (node.get("properties") or {}).items():
                if name == field:
                    found.append(resolve(prop))
                walk(prop)
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(schema)
    return found


def _non_null(prop: dict) -> list[dict]:
    return [b for b in prop.get("anyOf", [prop]) if b.get("type") != "null"]


def test_every_recipe_key_and_plant_age_is_checked_at_input():
    schemas = asyncio.run(_input_schemas())
    checked = {"recipe_key": set(), "plant_age_days": set()}
    for tool, schema in schemas.items():
        for prop in _field_schemas(schema, "recipe_key"):
            assert all(
                b.get("pattern") == RECIPE_KEY_PATTERN for b in _non_null(prop)
            ), f"{tool}: recipe_key has no format check"
            assert "at plant_age_days, if given" in prop.get(
                "description", ""
            ), f"{tool}: recipe_key description omits that the default is per age"
            checked["recipe_key"].add(tool)
        for prop in _field_schemas(schema, "plant_age_days"):
            assert all(
                b.get("minimum") == 0 for b in _non_null(prop)
            ), f"{tool}: plant_age_days has no minimum"
            checked["plant_age_days"].add(tool)
    # The seven tools that read raw traits.
    expected = {
        "core_load_experiment_data",
        "sleap_roots_qc_clean",
        "sleap_roots_qc_inspect",
        "sleap_roots_plot_trait_histograms",
        "sleap_roots_plot_trait_boxplots",
        "sleap_roots_plot_correlation_matrix",
        "phenotyping_segmentation_summarize_trait",
    }
    assert checked["recipe_key"] == expected
    assert checked["plant_age_days"] == expected


async def _call(tool: str, arguments: dict):
    from fastmcp import Client

    import bloom_mcp.server as server

    async with Client(server.mcp) as client:
        return await client.call_tool(tool, arguments, raise_on_error=False)


def test_load_experiment_data_refuses_a_bad_key_before_any_read(fake_supabase_db):
    result = asyncio.run(
        _call(
            "core_load_experiment_data",
            {"filename": "1", "recipe_key": "pipe-A; drop", "plant_age_days": -1},
        )
    )
    assert result.is_error
    assert fake_supabase_db.rpc_calls == []

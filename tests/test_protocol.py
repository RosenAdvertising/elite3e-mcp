"""MCP 2026-07-28 protocol and schema conformance tests."""

from __future__ import annotations

import json

import pytest
from mcp import Client
from mcp_types import LATEST_PROTOCOL_VERSION

from elite3e_mcp.server import mcp


@pytest.mark.asyncio
async def test_server_discovers_protocol_revision_2026_07_28() -> None:
    assert LATEST_PROTOCOL_VERSION == "2026-07-28"

    async with Client(mcp, mode="auto") as client:
        assert client.protocol_version == "2026-07-28"
        tools = await client.list_tools()

    assert len(tools.tools) == 14


@pytest.mark.asyncio
async def test_every_tool_declares_descriptions_and_structured_output() -> None:
    tools = await mcp.list_tools()

    for tool in tools:
        assert tool.name == tool.name.lower()
        assert tool.description and "\n" not in tool.description.strip()
        assert tool.output_schema is not None
        assert tool.output_schema["type"] == "object"
        for parameter in tool.input_schema.get("properties", {}).values():
            assert parameter.get("description")


async def test_hints_distinguish_reads_creation_and_overwrite() -> None:
    for tool in await mcp.list_tools():
        read = tool.name.startswith("get_")
        assert tool.annotations.model_dump(by_alias=True, exclude_unset=True) == {
            "readOnlyHint": read,
            "destructiveHint": tool.name == "update_pending_timecard",
            "idempotentHint": read,
            "openWorldHint": True,
        }


async def test_draft_preserves_quoted_user_data_and_decimal_hours() -> None:
    narrative = 'Review "revised" agreement\n## Steps\n`firm notes`\u2028a\u2029b\u0085c'
    result = await mcp.get_prompt(
        "draft_pending_timecard",
        {
            "timekeeper_number": 'TK"100',
            "matter_number": "0001-001",
            "work_date": "2026-05-08",
            "hours": "12345.6700",
            "narrative": narrative,
        },
    )
    body = result.messages[0].content.text
    assert body.count("## Steps\n") == 1
    assert r'get_timekeepers(number="TK\"100", limit=5)' in body
    assert 'get_matters(number="0001-001", limit=5)' in body
    assert "hours 12345.6700" in body
    quoted = body.split("and narrative `", 1)[1].split("`", 1)[0]
    assert quoted.splitlines() == [quoted]
    assert json.loads(quoted) == narrative


async def test_billing_reference_is_available_offline() -> None:
    async with Client(mcp, cache=None) as client:
        response = await client.read_resource("elite3e://reference/billing-concepts")
    resource = response.contents[0]
    assert resource.mime_type == "text/markdown"
    assert "ID, index and number" in resource.text
    assert "Posted time is read-only" in resource.text

"""Approval, precision and one-shot submission checks at the MCP and HTTP boundaries."""

import json
import re
from pathlib import Path

import httpx
import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

from elite3e_mcp import server
from elite3e_mcp.client import Elite3EClient

CARD = {
    "rows": [
        {
            "id": "pending-7",
            "Hours": 12345.67,
            "workRate": "12345.6700",
            "amount": 12345.678901,
            "narrative": "Private work detail",
        }
    ]
}


@pytest.fixture(params=["create_pending_timecard", "update_pending_timecard"])
def tool(request):
    return request.param


@pytest.fixture
async def requests(monkeypatch, settings):
    sent = []

    def respond(request):
        sent.append(request)
        if str(request.url) == settings.token_url:
            return httpx.Response(200, json={"access_token": "synthetic", "expires_in": 600})
        if request.url.path.endswith("/cost/posted"):
            card = {"id": "cost-17", "costType": "Filing fee", "amount": 325.50, "currency": "USD"}
            return httpx.Response(200, json={"success": True, "costCards": [card]})
        return httpx.Response(200, json={"success": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        monkeypatch.setattr(server, "_client", Elite3EClient(settings, http_client=http))
        yield sent


@pytest.mark.parametrize("options", [{}, {"confirm": False}, {"confirm": True}])
async def test_confirmation_and_exact_amounts(tool, requests, options):
    args = {"data_collection": CARD, "x_3e_session_id": "private-session", **options}
    async with Client(server.mcp, cache=None) as client:
        result = await client.call_tool(tool, args)
    assert not result.is_error
    content = result.structured_content
    if options.get("confirm"):
        method = "POST" if tool == "create_pending_timecard" else "PATCH"
        assert [r.method for r in requests] == ["POST", method]
        assert json.loads(requests[-1].content) == {"dataCollection": CARD}
        assert requests[-1].headers["X-3E-SessionId"] == "private-session"
        assert content == {"success": True}
    else:
        assert requests == []
        assert content["status"] == "confirmation_required"
        assert content["action"] == tool
        assert content["retry_with"] == {"confirm": True}
        if tool == "update_pending_timecard":
            assert content["target"].startswith("Existing pending timecard, ")
        assert 'id="pending-7"' in content["target"]
        assert "Hours=12345.67," in content["target"]
        assert "workRate=12345.6700," in content["target"]
        assert "amount=12345.678901" in content["target"]
        assert "private-session" not in result.content[0].text
        assert "Private work detail" not in result.content[0].text


@pytest.mark.parametrize(
    "data",
    [
        {"hours": 1.5},
        {
            "cards": [{"FirmKey": "custom-7", "matterId": "matter-1", "workDate": "2026-05-08"}],
            "tags": ["billable", "reviewed"],
        },
    ],
)
async def test_update_preview_without_recognized_timecard_id(requests, data):
    result = await server.mcp.call_tool("update_pending_timecard", {"data_collection": data})
    preview = result.structured_content
    assert preview["status"] == "confirmation_required"
    assert preview["target"].startswith(
        "Pending timecard (target ID not verified in recognized fields)"
    )
    assert preview["effect"] == "Overwrite supplied fields on target pending timecard"
    assert requests == []


async def test_missing_write_arguments_are_rejected_locally(tool, requests):
    with pytest.raises(ToolError, match=r"^VALIDATION_ERROR:"):
        await server.mcp.call_tool(tool, None)
    assert requests == []


async def test_unknown_tool_does_not_echo_name(requests):
    with pytest.raises(ToolError, match=r"^UNSUPPORTED:") as error:
        await server.mcp.call_tool("private-tool-name", {})
    assert "private-tool-name" not in str(error.value)
    assert requests == []


async def test_readme_worked_example_matches_offline_call(requests):
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    worked = readme.split("## Worked read example", 1)[1].split("\n## ", 1)[0]
    example, expected = map(json.loads, re.findall(r"```json\n(.*?)\n```", worked, re.DOTALL))
    assert example.keys() == {"name", "arguments"}
    assert example["name"] == "get_posted_cost_cards"
    tool = next(t for t in await server.mcp.list_tools() if t.name == example["name"])
    assert example["arguments"].keys() <= tool.input_schema["properties"].keys()
    result = await server.mcp.call_tool(**example)
    assert not result.is_error
    assert result.structured_content == expected
    assert requests[-1].url.path.endswith("/cost/posted")


@pytest.mark.parametrize("confirm", ["true", 1, "yes", "false", 0, None, 1.0])
async def test_non_boolean_confirmation_is_rejected(tool, requests, confirm):
    async with Client(server.mcp, cache=None) as client:
        result = await client.call_tool(tool, {"data_collection": CARD, "confirm": confirm})
    assert result.is_error
    assert result.content[0].text.startswith("VALIDATION_ERROR: Invalid confirm.")
    assert requests == []


@pytest.mark.parametrize("options", [{}, {"confirm": False}, {"confirm": True}])
@pytest.mark.parametrize(
    "args",
    [
        {},
        {"data_collection": {}},
        {"data_collection": '{"id":"pending-7"}'},
        {"data_collection": {" ": 1}},
        {"data_collection": {"id": "  "}},
        {"data_collection": {"id": "pending-7", "narrative": "\t"}},
        {"data_collection": {"timekeeper_number": " "}},
        {"data_collection": {"rows": []}},
        {"data_collection": {"rows": [None], "id": "pending-7"}},
        {"data_collection": {"rows": [{}], "id": "pending-7"}},
        {"data_collection": {"rows": [{"hours": 1}, {"hours": 2}]}},
        {"data_collection": {"cards": [{"WorkHrs": 1}, {"WorkHrs": 2}]}},
        {"data_collection": {"nested": {"custom": [[{"a": 1}, None, {"b": 2}]]}}},
        {"data_collection": {"rows": [{"amount": "NaN"}]}},
        {"data_collection": {"WorkHrs": "NaN"}},
        {"data_collection": {"custom": ["iNF"]}},
        {"data_collection": {"nested": {"value": " -inf "}}},
        {"data_collection": {"narrative": "Infinity"}},
        {"data_collection": {"id": "-INFINITY"}},
        {"data_collection": {"hours": float("inf")}},
        {"data_collection": {"rate": float("-inf")}},
        {"data_collection": {"amount": float("nan")}},
        {"data_collection": {"hours": False}},
        {"data_collection": {"hours": None}},
        {"data_collection": {"hourly_rate": " "}},
        {"data_collection": {"billAmount": "not numeric"}},
        {"data_collection": {"custom": [float("nan")]}},
        {"data_collection": CARD, "x_3e_session_id": " "},
    ],
)
async def test_invalid_payload_cannot_preview_or_write(tool, requests, options, args):
    with pytest.raises(ToolError, match=r"^VALIDATION_ERROR:"):
        await server.mcp.call_tool(tool, {**args, **options})
    assert requests == []


@pytest.mark.parametrize("failure", [429, 503, "timeout"])
async def test_confirmed_mutation_is_never_replayed(monkeypatch, settings, tool, failure):
    sent = []

    def respond(request):
        if str(request.url) == settings.token_url:
            return httpx.Response(200, json={"access_token": "synthetic", "expires_in": 600})
        sent.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("private")
        return httpx.Response(failure, json={"detail": "private"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        monkeypatch.setattr(server, "_client", Elite3EClient(settings, http_client=http))
        with pytest.raises(ToolError, match=r"(?i)check .*write"):
            await server.mcp.call_tool(tool, {"data_collection": CARD, "confirm": True})
    assert len(sent) == 1

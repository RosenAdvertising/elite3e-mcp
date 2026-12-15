"""Shared offline test configuration."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from mcp import Client

from elite3e_mcp import server
from elite3e_mcp.client import DEFAULT_LIMIT, MAX_PAGE_SIZE, REPORT_LIMIT, Elite3EClient
from elite3e_mcp.config import Settings
from elite3e_mcp.resources import PAGING_CLASS


@pytest.fixture
def settings() -> Settings:
    return Settings(
        base_url="https://tenant.example/3eapi",
        token_url="https://login.example/oauth2/token",
        client_id="test-client-id",
        client_secret="test-client-secret",
        auth_field="scope",
        auth_value="api://elite/.default",
        timeout_seconds=5,
        max_retries=2,
        backoff_seconds=0.001,
    )


@pytest.fixture
def gold_adapter(monkeypatch, settings):
    """Exercise real discovery, local previews and errors with a recording HTTP transport."""
    dates = {"start_date": "2026-05-01", "end_date": "2026-05-08"}
    week = {"timekeeper_number": "TK100", **dates}
    samples = {
        "timekeeper_time_compliance": week,
        "pending_time_narrative_review": week,
        "matter_cost_review": {"matter_number": "1000-001", **dates},
        "new_business_intake_status": {"job_number": "NBI-9"},
        "draft_pending_timecard": {
            "timekeeper_number": "TK100",
            "matter_number": "1000-001",
            "work_date": dates["start_date"],
            "hours": "1.25",
            "narrative": 'Review "draft" agreement',
        },
    }
    writes = {
        "create_pending_timecard": {"data_collection": {"hours": 1.25, "matter": "1000-001"}},
        "update_pending_timecard": {"data_collection": {"id": "pending-1", "hours": 1.5}},
    }
    statuses = {
        "AUTH_FAILED": 401,
        "PERMISSION_DENIED": 403,
        "NOT_FOUND": 404,
        "VALIDATION_ERROR": 422,
        "RATE_LIMITED": 429,
        "UPSTREAM_ERROR": 503,
        "UNSUPPORTED": 405,
    }

    @asynccontextmanager
    async def factory(_contract):
        requests = []
        mutations = []
        failure = None

        def respond(request):
            requests.append(request)
            if str(request.url) == settings.token_url:
                return httpx.Response(200, json={"access_token": "synthetic", "expires_in": 600})
            if request.method != "GET":
                mutations.append(request)
            code, marker = failure
            if code == "TIMEOUT":
                raise httpx.ReadTimeout(marker)
            return httpx.Response(statuses[code], json={"detail": marker})

        metadata = {}
        for tool in await server.mcp.list_tools():
            if "limit" in tool.input_schema["properties"]:
                default = REPORT_LIMIT if tool.name == "get_time_calendar_report" else DEFAULT_LIMIT
                bounds = {"default": default, "minimum": 1, "maximum": MAX_PAGE_SIZE}
                metadata[tool.name] = {
                    "pagination": {"class": PAGING_CLASS, "parameters": {"limit": bounds}}
                }

        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http,
            Client(server.mcp, cache=None) as client,
        ):
            vendor = Elite3EClient(replace(settings, max_retries=0), http_client=http)
            monkeypatch.setattr(server, "_client", vendor)

            async def error_probe(code, marker):
                nonlocal failure
                if failure is None:
                    assert not requests, "Discovery or preview made an HTTP request"
                failure = code, marker
                result = await client.call_tool("get_matters", {"number": "1000-001"})
                assert result.is_error
                return result.content[0].text

            yield SimpleNamespace(
                server=server.mcp,
                client=client,
                metadata=metadata,
                prompt_samples=samples,
                tool_samples=writes,
                mutations=mutations,
                error_probe=error_probe,
                stdio="elite3e_mcp.server:main",
            )

    return factory

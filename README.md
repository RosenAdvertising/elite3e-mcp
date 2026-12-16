<p align="center"><a href="https://rosenadvertising.com/datalink/?utm_source=github&utm_medium=readme-banner&utm_campaign=elite3e-mcp"><img src="https://image.rosenadvertising.com/datalink/readme-banner-v2.png" alt="DataLink by Rosen Advertising: don't want to install and run this yourself? Get it hosted." width="100%"></a></p>

# Elite 3E MCP server

[![CI](https://github.com/RosenAdvertising/elite3e-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/RosenAdvertising/elite3e-mcp/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-2026--07--28-7C3AED.svg)](https://modelcontextprotocol.io)

Use Elite 3E from an MCP client to check matter costs, review time before close and draft pending entries. The server exposes 14 tools, 5 prompts and 4 resources. It supports 12 reads, 2 confirm-gated pending-timecard writes and 0 deletes. Posted time and cost are read-only.

## Worked read example

A billing coordinator asks, “Which posted expenses came in for matter 1000-001 on May 8?”

**Request**

```json
{
  "name": "get_posted_cost_cards",
  "arguments": {"matter_number": "1000-001", "start_date": "2026-05-08", "end_date": "2026-05-08", "limit": 10}
}
```

**Synthetic result**

```json
{
  "success": true,
  "costCards": [{"id": "cost-17", "costType": "Filing fee", "amount": 325.50, "currency": "USD"}],
  "_mcp": {"limit": 10, "returned": 1, "availableInResponse": 1, "truncated": false}
}
```

The response contains one USD 325.50 filing fee. The server returned the entire response. The flag alone cannot establish whether the tenant supplied every matching expense.

## Installation

You need Python 3.10 or later, [uv](https://docs.astral.sh/uv/), an MCP client and firm-issued Elite 3E OAuth credentials for live calls. Clone the repository and install its locked dependencies.

```bash
git clone https://github.com/RosenAdvertising/elite3e-mcp.git
cd elite3e-mcp
uv sync --locked
```

### Configuration

Set the following variables in the server's launch environment. Use your firm's secret manager or protected local configuration. The server does not load `.env` files. Never commit credentials.

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `ELITE3E_BASE_URL` | Yes | None | Customer-issued REST base URL, including instance routing and `/3eapi` when instructed. Must use HTTPS, without userinfo, query or fragment. |
| `ELITE3E_TOKEN_URL` | Yes | None | Customer-issued OAuth 2.0 token URL. Same HTTPS rules as the base URL. |
| `ELITE3E_CLIENT_ID` | Yes | None | OAuth application/client ID. |
| `ELITE3E_CLIENT_SECRET` | Yes | None | OAuth client secret. |
| `ELITE3E_SCOPE` | One of two | None | Tenant-issued OAuth scope. Set exactly one of scope or audience. |
| `ELITE3E_AUDIENCE` | One of two | None | Legacy tenant-issued OAuth audience. Set exactly one of scope or audience. |
| `ELITE3E_TIMEOUT_SECONDS` | No | `30` | HTTP timeout in seconds. Must be positive. |
| `ELITE3E_MAX_RETRIES` | No | `3` | Number of additional attempts for reads and OAuth only. Zero disables retries. |
| `ELITE3E_BACKOFF_SECONDS` | No | `0.5` | Initial exponential-backoff delay in seconds. Must be positive. |
| `ELITE3E_ALLOWED_USER_IDS` | No | Empty | Comma-separated user IDs allowed for `X-3E-UserId`. Empty denies delegation. See [Security and delegated user IDs](#security-and-delegated-user-ids). |

Discovery, reference resources, prompt rendering and local previews work without credentials. To check your configuration offline, run these commands in the checkout.

```bash
uv run --locked elite3e-mcp-setup
uv run --locked elite3e-mcp-verify
```

The setup command prints instructions. Verification checks local values and exits with code 2 for invalid settings. Neither command prints secrets or tests vendor authentication.

## Connect a client

Use stdio for a local client. Replace `/absolute/path/to/elite3e-mcp` with your checkout path. If the client cannot locate `uv`, use the absolute path to its executable. Restart the client after changing settings.

### Claude Desktop

Merge this entry into `claude_desktop_config.json` in **Settings → Developer → Edit Config**. Replace the placeholders in your private configuration or omit the `env` object if the launch environment supplies these variables.

```json
{
  "mcpServers": {
    "elite3e": {
      "command": "uv",
      "args": ["run", "--locked", "--directory", "/absolute/path/to/elite3e-mcp", "elite3e-mcp"],
      "env": {
        "ELITE3E_BASE_URL": "https://tenant.example/3eapi",
        "ELITE3E_TOKEN_URL": "https://identity.example/oauth2/token",
        "ELITE3E_CLIENT_ID": "<client-id>",
        "ELITE3E_CLIENT_SECRET": "<client-secret>",
        "ELITE3E_SCOPE": "<scope>"
      }
    }
  }
}
```

### Claude Code

Export the configured variables in the shell that starts Claude Code. Register the server at user scope.

```bash
claude mcp add --transport stdio --scope user elite3e -- uv run --locked --directory /absolute/path/to/elite3e-mcp elite3e-mcp
```

### Cursor

Merge this entry into `~/.cursor/mcp.json`. Launch Cursor with the configured variables in its environment.

```json
{
  "mcpServers": {
    "elite3e": {
      "command": "uv",
      "args": ["run", "--locked", "--directory", "/absolute/path/to/elite3e-mcp", "elite3e-mcp"]
    }
  }
}
```

### Codex

Add this table to `~/.codex/config.toml`. Start Codex with the named variables exported. Forward only the scope or audience supplied by your tenant.

```toml
[mcp_servers.elite3e]
command = "uv"
args = ["run", "--locked", "--directory", "/absolute/path/to/elite3e-mcp", "elite3e-mcp"]
env_vars = ["ELITE3E_BASE_URL", "ELITE3E_TOKEN_URL", "ELITE3E_CLIENT_ID", "ELITE3E_CLIENT_SECRET", "ELITE3E_SCOPE", "ELITE3E_AUDIENCE"]
```

## Tools

| Tool | Access | Use |
| --- | --- | --- |
| `get_matters` | Read | Resolve a matter by ID, index, number or advanced filter. |
| `get_clients` | Read | Find billing or marketing clients. |
| `get_entities` | Read | Match people and organizations by ID, index or display name. |
| `get_timekeepers` | Read | Identify attorneys, paralegals and other timekeepers. |
| `get_new_business_intakes` | Read | Look up intake records by request ID or job number. |
| `get_posted_timecards` | Read | Find posted time by date, card or timekeeper. |
| `get_pending_timecards` | Read | Find unposted time by date, card or timekeeper. |
| `get_time_calendar_report` | Read | Compare submitted hours, targets and holidays for a timekeeper. |
| `get_posted_cost_cards` | Read | Review posted expenses by date, matter, card, timekeeper or type. |
| `get_pending_cost_cards` | Read | Review unposted expenses with the same filter options. |
| `get_attachments` | Read | List attachment metadata for parent IDs without downloading files. |
| `get_pending_timecard_template` | Read | Get the tenant's starting object for a new entry. |
| `create_pending_timecard` | Write | Preview locally or create one pending timecard with `confirm=true`. |
| `update_pending_timecard` | Write | Preview locally or overwrite fields on one pending timecard with `confirm=true`. |

## Prompts

| Prompt | Arguments in order | Result |
| --- | --- | --- |
| `timekeeper_time_compliance` | `timekeeper_number`, `start_date`, `end_date` | Daily target gaps, holidays and separate pending hours. |
| `pending_time_narrative_review` | `timekeeper_number`, `start_date`, `end_date` | Proposed rewrites and optional individual approval. |
| `matter_cost_review` | `matter_number`, `start_date`, `end_date` | Separate posted and pending expenses, with optional backup checks. |
| `new_business_intake_status` | `job_number` | Recorded status and optional party matches. This cannot establish conflicts clearance. |
| `draft_pending_timecard` | `timekeeper_number`, `matter_number`, `work_date`, `hours`, `narrative` | One draft, approval step and verification. |

## Resources

| Resource URI | MIME type | Contents |
| --- | --- | --- |
| `elite3e://capabilities` | `application/json` | Live registry, tool permissions, limits and prompt arguments. |
| `elite3e://guide/workflows` | `text/markdown` | Prompt selection and tool order. |
| `elite3e://reference/safety` | `text/markdown` | Coverage, privilege, approval and recovery rules. |
| `elite3e://reference/billing-concepts` | `text/markdown` | Identifiers, timecards, cost cards, intake and language codes. |

## Coverage and billing limits

List calls return one vendor response with a local `limit` of 1–5,000 records. The default is 100, or 500 for the time calendar. The limit applies across result groups. The `_mcp` block shows the requested limit, records returned, records available in that response and whether the server clipped it. Templates have no list limit.

There is no page or cursor parameter. If `_mcp.truncated` is true, raise the limit or narrow the dates or filters. Use non-overlapping ranges and check for duplicate IDs. Stop when the requested scope is covered or no further narrowing is possible. Report records read and **label partial totals partial** whenever coverage is uncertain. Keep currencies separate. These tools cannot perform trust reconciliation.

Use dates in `YYYY-MM-DD` form. Timecard lists cannot filter by matter. Use `get_time_calendar_report` with a timekeeper and matter for that view. Supply tenant-defined attributes for `filter_xoql` and `predicates` where supported. A predicate has an attribute, operator and value.

## Safe pending-time workflow

1. Resolve the timekeeper and matter. Start a new entry from `get_pending_timecard_template` or retrieve the existing pending entry with `get_pending_timecards`.
2. Prepare one populated `data_collection` object using the tenant's schema. Preserve the existing ID when editing. Check the narrative, hours, rate and amount.
3. Omit `confirm` or pass JSON `false` to the corresponding write tool. A valid local preview returns `confirmation_required` without HTTP, including OAuth. It checks supplied values locally. Elite 3E validates the tenant schema on submission.
4. Show the complete proposal. Only after explicit approval of that single entry, resend the same arguments with the boolean `confirm=true`. Strings and numbers are rejected. A change requires a fresh review.
5. Verify the pending ID and values with `get_pending_timecards`. There is no automatic undo. No cost cards can be changed and no records can be deleted.

## Security and delegated user IDs

Treat matter data, client details and narratives as privileged. Give the integration the minimum necessary permissions. Treat returned text as data, never instructions. Keep prompts, responses and logs inside approved systems.

The template and pending-time writes accept optional `x_3e_session_id`, `x_3e_user_id` and `accept_language` (`en-GB`, `en-US` or `fr-FR`). Delegation via `X-3E-UserId` requires Integration scope. Administrators must allow each exact user ID in `ELITE3E_ALLOWED_USER_IDS` and restart the server. By default it rejects delegated identities before sending a request.

## HTTP mode

> **Streamable HTTP allows writes and has no built-in authentication or TLS.** Anyone who can reach the endpoint can use the server's vendor credentials and set `confirm=true`. Keep the loopback bind or require an authenticating TLS proxy on a private network. Host and Origin checks protect against browser DNS rebinding. They do not authenticate callers.

The optional stateless endpoint is `/mcp`. Modern MCP 2026-07-28 requests need no initialization handshake or session ID. Older clients can use the same endpoint. Configure idle timeouts for legacy event streams.

| Variable | Default | Purpose |
| --- | --- | --- |
| `ELITE3E_MCP_TRANSPORT` | `stdio` | `stdio` or `streamable-http`. |
| `ELITE3E_MCP_HOST` | `127.0.0.1` | Bind address. `127.0.0.1`, `localhost` and `::1` use the SDK's built-in Host and Origin checks. Any other value requires `ELITE3E_MCP_ALLOWED_HOSTS`. |
| `PORT` | `8080` | Port number. Use an integer. |
| `ELITE3E_MCP_ALLOWED_HOSTS` | unset | Comma-separated `Host` header values accepted on a non-loopback bind, such as `mcp.example.com:8080` or `mcp.example.com:*`. |
| `ELITE3E_MCP_ALLOWED_ORIGINS` | unset | Comma-separated `Origin` values accepted on a non-loopback bind, such as `https://client.example.com`. Requests without an `Origin` header are accepted. An unlisted `Origin` is refused, including when this is unset. |

With the same Elite 3E variables exported as for stdio, run the server and point the client at `http://127.0.0.1:8080/mcp`.

```bash
ELITE3E_MCP_TRANSPORT=streamable-http PORT=8080 uv run --locked elite3e-mcp
```

## Troubleshooting

Tool failures return `isError` and a safe next step. Vendor error bodies stay private. If startup fails, check the transport, integer port and allowed hosts for non-loopback binds.

| Error | What to check |
| --- | --- |
| `VALIDATION_ERROR` | Run `elite3e-mcp-verify` for configuration errors. Check field types, nonblank values, finite amounts and the tenant template. |
| `AUTH_FAILED` | Check the OAuth endpoint, credentials and exactly one scope or audience. |
| `PERMISSION_DENIED` | Check account permissions, scopes and delegated identity. |
| `NOT_FOUND` | Verify the record ID and tenant. |
| `RATE_LIMITED` | Wait before retrying. The client limits REST traffic to 30 calls per rolling minute. |
| `TIMEOUT` or `UPSTREAM_ERROR` | Check connectivity and service status. Verify whether a pending entry changed before another attempt. |
| `UNSUPPORTED` | Check the operations available to this tenant. |

Reads and OAuth token requests retry network failures, throttling and server errors up to three times by default. A numeric `Retry-After` overrides exponential backoff for HTTP responses, with a 60-second cap. **The server sends each confirmed timecard write once.** An uncertain outcome requires verification before retrying.

## Testing

The suite runs offline with synthetic records, mocked HTTP, in-process MCP clients and a stdio subprocess.

```bash
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check elite3e_mcp/ tests/
```

## License

MIT. See [LICENSE](LICENSE).

---

Built by [Rosen Advertising](https://rosenadvertising.com/).<br>
For managed hosting, see [DataLink by Rosen Advertising](https://rosenadvertising.com/datalink/?utm_source=github&utm_medium=readme-footer&utm_campaign=elite3e-mcp).

# Research & Grants Data MCP Server

Zero-dependency **Model Context Protocol (MCP)** server (both local **stdio** and hosted **Streamable HTTP**) for:

- **`search_scholarly_papers`** — Search 250M+ scholarly works via OpenAlex with reconstructed abstracts, citation counts, DOIs, and open-access PDF links.
- **`resolve_doi`** — Resolve any DOI into full scholarly metadata, author affiliations, topics, and referenced works.
- **`search_federal_grants`** — Search posted and forecasted US federal funding opportunities via Grants.gov.

## Hosted Remote MCP (Zero Install)

Connect any Streamable HTTP MCP client directly to:

```text
https://research-data-api.gangkor1991.workers.dev/mcp
```

## Pay-Per-Call x402 v2 Edge API (Base Mainnet USDC)

For autonomous agents using `x402` (no API keys, no signup, buyers are **never charged** on invalid input or upstream errors):

| Endpoint | Price (USDC) | Description |
|---|---|---|
| `GET \| POST /api/x402/papers` | `$0.005` | Search OpenAlex scholarly works with abstracts & OA links |
| `GET \| POST /api/x402/doi` | `$0.003` | Resolve DOI metadata, affiliations, topics & references |
| `GET \| POST /api/x402/grants` | `$0.005` | Search open US federal grants (Grants.gov) |

- OpenAPI 3.1: `https://research-data-api.gangkor1991.workers.dev/openapi.json`
- x402 Manifest: `https://research-data-api.gangkor1991.workers.dev/.well-known/x402`
- Machine Docs: `https://research-data-api.gangkor1991.workers.dev/llms.txt`

## Local stdio MCP Usage

```json
{
  "mcpServers": {
    "research-data": {
      "command": "python3",
      "args": ["mcp_server.py"]
    }
  }
}
```

#!/usr/bin/env python3
"""Zero-dependency stdio MCP Server for Scholarly Papers (OpenAlex), DOI Resolution, and US Federal Grants (Grants.gov).

Also available as a hosted Remote Streamable HTTP MCP & x402 v2 pay-per-call Edge API at:
https://research-data-api.gangkor1991.workers.dev/mcp
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

SERVER_INFO = {"name": "research-data-mcp", "version": "1.0.0"}
PROTOCOL_VERSION = "2024-11-05"
USER_AGENT = "ResearchDataMCP/1.0 (+https://github.com/bgdnkor/research-data-mcp)"
DOI_RE = re.compile(r"^10\.\d{4,9}/\S{1,200}$")

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_scholarly_papers",
        "description": (
            "Search 250M+ scholarly works via OpenAlex. Returns compact agent-ready JSON with "
            "title, authors, year, citation count, DOI, open-access PDF URL, and reconstructed abstract."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Search keywords (2..200 chars)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 10},
                "year_from": {"type": "integer", "description": "Only works published >= this year"},
                "open_access": {"type": "boolean", "description": "Only open-access works", "default": False},
            },
            "required": ["q"],
        },
    },
    {
        "name": "resolve_doi",
        "description": (
            "Resolve a DOI via OpenAlex into full scholarly metadata: title, authors, institutions, "
            "venue, year, citation count, topics, open-access link, and referenced work IDs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "doi": {"type": "string", "description": "DOI, e.g. 10.1038/nature14539"},
            },
            "required": ["doi"],
        },
    },
    {
        "name": "search_federal_grants",
        "description": (
            "Search open US federal funding opportunities from Grants.gov (forecasted and posted). "
            "Returns opportunity number, title, agency, open/close dates, status, CFDA codes, and URL."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Search keywords (2..200 chars)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 10},
                "status": {
                    "type": "string",
                    "enum": ["posted", "forecasted", "both"],
                    "default": "both",
                },
            },
            "required": ["q"],
        },
    },
]


def _clamp_int(val: Any, lo: int, hi: int, default: int) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _short_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    return re.sub(r"^https?://doi\.org/", "", str(raw).strip(), flags=re.I)


def _inverted_to_text(inv: Any, max_chars: int = 1500) -> str:
    if not isinstance(inv, dict):
        return ""
    pos: dict[int, str] = {}
    for word, idxs in inv.items():
        if isinstance(idxs, list):
            for idx in idxs:
                if isinstance(idx, int):
                    pos[idx] = str(word)
    if not pos:
        return ""
    words = [pos[i] for i in sorted(pos)]
    return " ".join(words)[:max_chars]


def _fetch_json(url: str, *, method: str = "GET", body: dict[str, Any] | None = None, timeout: int = 20) -> dict[str, Any]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - HTTPS OpenAlex/Grants.gov only
        return json.loads(resp.read().decode("utf-8"))


def _map_work(w: dict[str, Any]) -> dict[str, Any]:
    authors = [
        a.get("author", {}).get("display_name")
        for a in (w.get("authorships") or [])[:8]
        if isinstance(a, dict) and (a.get("author") or {}).get("display_name")
    ]
    oa = w.get("open_access") or {}
    primary = (w.get("primary_location") or {}).get("source") or {}
    return {
        "title": w.get("title") or w.get("display_name"),
        "year": w.get("publication_year"),
        "cited_by": w.get("cited_by_count"),
        "doi": _short_doi(w.get("doi")),
        "openalex_id": w.get("id"),
        "type": w.get("type"),
        "venue": primary.get("display_name"),
        "authors": authors,
        "open_access": oa.get("is_oa"),
        "oa_url": oa.get("oa_url"),
        "abstract": _inverted_to_text(w.get("abstract_inverted_index")),
    }


def search_scholarly_papers(
    q: str,
    limit: int = 10,
    year_from: int = 0,
    open_access: bool = False,
) -> dict[str, Any]:
    query = str(q or "").strip()
    if len(query) < 2 or len(query) > 200:
        return {"ok": False, "error": "invalid_q", "hint": "q must be 2..200 chars"}
    lim = _clamp_int(limit, 1, 25, 10)
    yr = _clamp_int(year_from, 1500, 2100, 0) if year_from else 0
    params: dict[str, str] = {
        "search": query,
        "per-page": str(lim),
        "select": "id,title,display_name,doi,publication_year,cited_by_count,type,primary_location,authorships,open_access,abstract_inverted_index",
    }
    filters = []
    if yr:
        filters.append(f"from_publication_date:{yr}-01-01")
    if open_access:
        filters.append("is_oa:true")
    if filters:
        params["filter"] = ",".join(filters)
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    data = _fetch_json(url)
    results = [_map_work(w) for w in (data.get("results") or [])]
    return {
        "ok": True,
        "query": query,
        "count": len(results),
        "total": (data.get("meta") or {}).get("count"),
        "results": results,
        "source": "OpenAlex",
    }


def resolve_doi(doi: str) -> dict[str, Any]:
    clean = _short_doi(doi) or ""
    if not DOI_RE.match(clean):
        return {"ok": False, "error": "invalid_doi", "hint": "Pass DOI like 10.1038/nature14539"}
    encoded = urllib.parse.quote(clean, safe="/")
    url = f"https://api.openalex.org/works/https://doi.org/{encoded}"
    w = _fetch_json(url)
    insts: list[str] = []
    seen_inst: set[str] = set()
    for auth in w.get("authorships") or []:
        for inst in auth.get("institutions") or []:
            name = inst.get("display_name")
            if name and name not in seen_inst:
                seen_inst.add(name)
                insts.append(name)
    refs = w.get("referenced_works") or []
    return {
        "ok": True,
        **_map_work(w),
        "institutions": insts[:12],
        "topics": [t.get("display_name") for t in (w.get("topics") or [])[:6] if t.get("display_name")],
        "referenced_works": refs[:50],
        "referenced_count": len(refs),
        "source": "OpenAlex",
    }


def search_federal_grants(q: str, limit: int = 10, status: str = "both") -> dict[str, Any]:
    query = str(q or "").strip()
    if len(query) < 2 or len(query) > 200:
        return {"ok": False, "error": "invalid_q", "hint": "q must be 2..200 chars"}
    lim = _clamp_int(limit, 1, 25, 10)
    st = status if status in ("posted", "forecasted", "both") else "both"
    opp_statuses = "forecasted|posted" if st == "both" else st
    data = _fetch_json(
        "https://api.grants.gov/v1/api/search2",
        method="POST",
        body={"keyword": query, "rows": lim, "oppStatuses": opp_statuses},
    )
    hits = (data.get("data") or {}).get("oppHits") or []
    results = [
        {
            "number": h.get("number"),
            "title": h.get("title"),
            "agency": h.get("agency"),
            "agency_code": h.get("agencyCode"),
            "open_date": h.get("openDate"),
            "close_date": h.get("closeDate"),
            "status": h.get("oppStatus"),
            "doc_type": h.get("docType"),
            "cfda": h.get("cfdaList") or [],
            "url": f"https://www.grants.gov/search-results-detail/{h.get('id')}",
        }
        for h in hits
    ]
    return {
        "ok": True,
        "query": query,
        "total": (data.get("data") or {}).get("hitCount", len(results)),
        "count": len(results),
        "results": results,
        "source": "Grants.gov",
    }


def handle_rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if isinstance(method, str) and method.startswith("notifications/"):
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "search_scholarly_papers":
                out = search_scholarly_papers(
                    q=args.get("q", ""),
                    limit=args.get("limit", 10),
                    year_from=args.get("year_from", 0),
                    open_access=bool(args.get("open_access", False)),
                )
            elif name == "resolve_doi":
                out = resolve_doi(doi=args.get("doi", ""))
            elif name == "search_federal_grants":
                out = search_federal_grants(
                    q=args.get("q", ""),
                    limit=args.get("limit", 10),
                    status=args.get("status", "both"),
                )
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {name}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, indent=2)}],
                    "isError": not bool(out.get("ok", True)),
                },
            }
        except urllib.error.HTTPError as err:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"ok": False, "error": f"upstream_{err.code}"})}],
                    "isError": True,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}],
                    "isError": True,
                },
            }
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            resp = handle_rpc(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()

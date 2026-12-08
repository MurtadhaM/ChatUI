"""Agent tools: knowledge search, SharePoint and Power BI operations.

Each handler returns (text_for_llm, sources_for_ui).
"""
from __future__ import annotations

from typing import Any

from ..connectors.graph import ConnectorError
from ..connectors.powerbi import PowerBIConnector
from ..connectors.sharepoint import SharePointConnector
from ..knowledge import store
from ..knowledge import sync as sp_sync
from ..knowledge.retriever import index as retriever_index

TOOL_SCHEMAS: list[dict] = [
    {"type": "function", "function": {
        "name": "search_knowledge",
        "description": "Search the indexed knowledge base (files from the watched local folder "
        "and synced SharePoint documents). Use this for questions about the user's documents, "
        "specs, notes, spreadsheets, decks and data files.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Search phrase"},
            "top_k": {"type": "integer", "description": "Number of results (default 5)"},
        }, "required": ["query"]},
    }},
    {"type": "function", "function": {
        "name": "list_knowledge_files",
        "description": "List the files currently indexed in the knowledge base with their status.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "sharepoint_search_sites",
        "description": "Search SharePoint Online sites by name via Microsoft Graph.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Site name search term"},
        }, "required": ["query"]},
    }},
    {"type": "function", "function": {
        "name": "sharepoint_sync_folder",
        "description": "Download and index every file in a SharePoint document-library folder so "
        "they become searchable knowledge. Find the site first with sharepoint_search_sites.",
        "parameters": {"type": "object", "properties": {
            "site_query": {"type": "string", "description": "Site name (search term)"},
            "folder_path": {"type": "string", "description": "Folder path inside the site's "
                "default document library, e.g. 'Reports/2026'. Empty means the library root."},
        }, "required": ["site_query"]},
    }},
    {"type": "function", "function": {
        "name": "powerbi_list_workspaces",
        "description": "List Power BI workspaces the service principal can access.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "powerbi_list_datasets",
        "description": "List Power BI semantic models (datasets) in a workspace. Omit "
        "workspace_id to use the first accessible workspace.",
        "parameters": {"type": "object", "properties": {
            "workspace_id": {"type": "string"},
        }},
    }},
    {"type": "function", "function": {
        "name": "powerbi_list_reports",
        "description": "List Power BI reports in a workspace.",
        "parameters": {"type": "object", "properties": {
            "workspace_id": {"type": "string"},
        }},
    }},
    {"type": "function", "function": {
        "name": "powerbi_query",
        "description": "Run a DAX query against a Power BI dataset via the ExecuteQueries REST "
        "API. Example: EVALUATE TOPN(20, 'Sales'). List datasets first if you don't know the id.",
        "parameters": {"type": "object", "properties": {
            "dax": {"type": "string"},
            "dataset_id": {"type": "string", "description": "Dataset (semantic model) GUID"},
            "workspace_id": {"type": "string"},
        }, "required": ["dax"]},
    }},
]


def _fmt_rows(rows: list[dict], limit: int = 25) -> str:
    if not rows:
        return "(no rows)"
    cols: list[str] = []
    for r in rows[:10]:
        for k in r.keys():
            if k not in cols:
                cols.append(k)

    def cell(v: Any) -> str:
        s = "" if v is None else str(v)
        return s.replace("|", "/").replace("\n", " ")[:60]

    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for r in rows[:limit]:
        lines.append("| " + " | ".join(cell(r.get(c)) for c in cols) + " |")
    if len(rows) > limit:
        lines.append(f"... ({len(rows) - limit} more rows)")
    return "\n".join(lines)


def _search_knowledge(query: str, top_k: int = 5) -> tuple[str, list[dict]]:
    results = retriever_index.search(query, top_k=min(max(int(top_k or 5), 1), 10))
    if not results:
        return (
            "No matching content in the knowledge base. The user can add files to the watched "
            "folder (they are indexed automatically) or sync a SharePoint folder.",
            [],
        )
    lines = []
    sources = []
    for i, r in enumerate(results, 1):
        sec = f" - {r['section']}" if r.get("section") else ""
        lines.append(f"[{i}] {r['name']}{sec}\n{r['text'][:1200]}")
        sources.append({
            "name": r["name"],
            "section": r.get("section"),
            "path": r["path"],
            "source_type": r.get("source_type"),
            "snippet": r["text"][:300],
        })
    return "\n\n".join(lines), sources


def _list_knowledge_files() -> tuple[str, list[dict]]:
    rows = store.list_files()
    if not rows:
        return "The knowledge base is empty.", []
    lines = [
        f"- {r['name']} ({r['source_type']}, {r['chunks']} chunks, {r['status']}"
        + (f" - {r['error']}" if r["error"] else "") + ")"
        for r in rows
    ]
    return "Indexed files:\n" + "\n".join(lines), []


def _sharepoint_search_sites(query: str) -> tuple[str, list[dict]]:
    sites = SharePointConnector().search_sites(query)
    if not sites:
        return f"No SharePoint sites matched '{query}'.", []
    lines = [f"- {s.get('displayName')} (id: {s['id']}) - {s.get('webUrl', '')}" for s in sites]
    return "SharePoint sites found:\n" + "\n".join(lines), []


def _sharepoint_sync_folder(site_query: str, folder_path: str = "") -> tuple[str, list[dict]]:
    if not site_query.strip():
        raise ValueError("Choose a SharePoint site to sync.")
    sp = SharePointConnector()
    sites = sp.search_sites(site_query)
    if not sites:
        return f"No SharePoint site matched '{site_query}'.", []
    site = sites[0]
    drives = sp.list_drives(site["id"])
    if not drives:
        return f"Site '{site.get('displayName')}' has no document libraries.", []
    drive = drives[0]
    summary = sp_sync.sync_folder(
        site["id"], drive["id"], folder_path or "", site_name=site.get("displayName", "")
    )
    lines = [
        f"Synced SharePoint folder '{summary['folder']}' from site '{summary['site']}' "
        f"(library '{drive.get('name')}'): {summary['downloaded']} file(s) downloaded and "
        f"indexed, {summary['skipped']} skipped, {len(summary['errors'])} errors."
    ]
    lines.extend(f"  - {e}" for e in summary["errors"][:10])
    return "\n".join(lines), []


def _powerbi_list_workspaces() -> tuple[str, list[dict]]:
    groups = PowerBIConnector().list_workspaces()
    if not groups:
        return "No Power BI workspaces are visible to the service principal.", []
    lines = [f"- {g['name']} (id: {g['id']})" for g in groups]
    return "Power BI workspaces:\n" + "\n".join(lines), []


def _powerbi_list_datasets(workspace_id: str | None = None) -> tuple[str, list[dict]]:
    pbi = PowerBIConnector()
    ws = pbi.resolve_workspace(workspace_id)
    datasets = pbi.list_datasets(ws)
    if not datasets:
        return "No datasets (semantic models) found in this workspace.", []
    lines = [
        f"- {d['name']} (id: {d['id']})"
        + (f" - by {d['configuredBy']}" if d.get("configuredBy") else "")
        for d in datasets
    ]
    return f"Datasets in workspace {ws}:\n" + "\n".join(lines), []


def _powerbi_list_reports(workspace_id: str | None = None) -> tuple[str, list[dict]]:
    pbi = PowerBIConnector()
    ws = pbi.resolve_workspace(workspace_id)
    reports = pbi.list_reports(ws)
    if not reports:
        return "No reports found in this workspace.", []
    lines = [f"- {r['name']} (id: {r['id']})" for r in reports]
    return f"Reports in workspace {ws}:\n" + "\n".join(lines), []


def _powerbi_query(dax: str, dataset_id: str | None = None, workspace_id: str | None = None) -> tuple[str, list[dict]]:
    pbi = PowerBIConnector()
    ws = pbi.resolve_workspace(workspace_id)
    note = ""
    if not dataset_id:
        datasets = pbi.list_datasets(ws)
        if not datasets:
            return "No datasets in the workspace - cannot run the DAX query.", []
        dataset_id = datasets[0]["id"]
        note = f"(using dataset '{datasets[0]['name']}'; pass dataset_id to target another)\n\n"
    data = pbi.execute_query(ws, dataset_id, dax.strip())
    tables = data.get("results", [{}])[0].get("tables", [])
    out = [note + f"DAX results (workspace {ws}, dataset {dataset_id}):"]
    for table in tables:
        out.append(_fmt_rows(table.get("rows", [])))
    return "\n\n".join(out), []


_HANDLERS = {
    "search_knowledge": _search_knowledge,
    "list_knowledge_files": _list_knowledge_files,
    "sharepoint_search_sites": _sharepoint_search_sites,
    "sharepoint_sync_folder": _sharepoint_sync_folder,
    "powerbi_list_workspaces": _powerbi_list_workspaces,
    "powerbi_list_datasets": _powerbi_list_datasets,
    "powerbi_list_reports": _powerbi_list_reports,
    "powerbi_query": _powerbi_query,
}


def run_tool(name: str, args: dict) -> tuple[str, list[dict]]:
    handler = _HANDLERS.get(name)
    if not handler:
        return f"Unknown tool '{name}'.", []
    try:
        return handler(**args)
    except ConnectorError as exc:
        return f"Tool '{name}' failed: {exc}", []
    except ValueError as exc:
        return f"Tool '{name}' failed: {exc}", []
    except TypeError as exc:
        return f"Tool '{name}' got bad arguments: {exc}", []
    except Exception as exc:  # noqa: BLE001
        return f"Tool '{name}' failed: {type(exc).__name__}: {exc}", []

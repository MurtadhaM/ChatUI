"""SharePoint Online connector (Microsoft Graph, app-only auth)."""
from __future__ import annotations

from collections.abc import Iterator
from urllib.parse import quote

from .graph import GRAPH_BASE, ConnectorError, GraphClient, shared_client


class SharePointConnector:
    def __init__(self, http: GraphClient | None = None):
        self.http = http or shared_client()

    def _items(self, path: str, params: dict | None = None) -> Iterator[dict]:
        url = f"{GRAPH_BASE}/{path}"
        while url:
            page = self.http.get(url, params=params) if params else self.http.get(url)
            yield from page["value"]
            url = page.get("@odata.nextLink")
            if url and not url.startswith(GRAPH_BASE + "/"):
                raise ConnectorError(None, "Microsoft Graph returned an invalid pagination link.")
            params = None  # nextLink already contains the query and skip token

    def search_sites(self, query: str) -> list[dict]:
        term = (query or "").strip()
        if term and term != "*":
            try:
                return list(self._items("sites", {"search": term}))
            except ConnectorError as exc:
                if exc.status != 500:
                    raise
                # Some tenants can enumerate sites while their search index returns 500.
        term = "" if term == "*" else term.casefold()
        return [
            site for site in self._items("sites/getAllSites")
            if not site.get("isPersonalSite") and any(
                term in (site.get(key) or "").casefold() for key in ("displayName", "name", "webUrl")
            )
        ]

    def get_site(self, site_id: str) -> dict:
        return dict(self.http.get(f"{GRAPH_BASE}/sites/{site_id}"))

    def list_drives(self, site_id: str) -> list[dict]:
        return list(self._items(f"sites/{site_id}/drives"))

    def list_folder(self, drive_id: str, folder_path: str = "") -> list[dict]:
        path = quote((folder_path or "").strip("/"))
        root = f"root:/{path}:" if path else "root"
        return list(self._items(f"drives/{drive_id}/{root}/children", {
            "$top": 200,
            "$select": "id,name,size,file,folder,parentReference,lastModifiedDateTime",
        }))

    def download_file(self, drive_id: str, item_id: str) -> bytes:
        data = self.http.get(f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}/content", raw=True)
        if not isinstance(data, bytes):
            raise ConnectorError(None, "Microsoft Graph returned invalid file content.")
        return data

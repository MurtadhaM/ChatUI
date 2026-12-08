"""Power BI REST API connector (service principal / app-only auth)."""
from __future__ import annotations

from ..azauth import POWERBI_SCOPE
from ..config import settings
from .graph import GraphClient, shared_client

PBI_BASE = "https://api.powerbi.com/v1.0/myorg"

PBI_HINTS = {
    401: "Access token rejected - check the client secret and that the app is enabled for Power BI APIs.",
    403: "Power BI refused access. A tenant admin must enable 'Service principals can use Power BI APIs' "
    "(Admin portal > Tenant settings > Developer settings) and the service principal must be added to "
    "the workspace as Admin/Member/Contributor.",
    404: "Workspace or dataset not found - check the IDs.",
}


class PowerBIConnector:
    def __init__(self, http: GraphClient | None = None):
        self.http = http or shared_client()

    def _req(self, method: str, url: str, **kwargs):
        return self.http.request(method, url, scope=POWERBI_SCOPE, hints=PBI_HINTS, **kwargs)

    # --- Workspaces ---------------------------------------------------------
    def list_workspaces(self) -> list[dict]:
        # Note: the non-admin /groups endpoint rejects $filter on 'state'
        # (admin-only), so filter client-side instead.
        data = self._req("GET", f"{PBI_BASE}/groups")
        groups = [g for g in data.get("value", []) if g.get("state", "Active") == "Active"]
        return list(groups)

    def resolve_workspace(self, workspace_id: str | None) -> str:
        ws = (workspace_id or settings.powerbi_workspace_id or "").strip()
        if ws:
            return ws
        groups = self.list_workspaces()
        if not groups:
            raise ValueError(
                "No Power BI workspaces are visible to the service principal. Add the app to a "
                "workspace and enable service-principal API access in the admin center."
            )
        return str(groups[0]["id"])

    # --- Reports / datasets -------------------------------------------------
    def list_reports(self, workspace_id: str) -> list[dict]:
        data = self._req("GET", f"{PBI_BASE}/groups/{workspace_id}/reports")
        return list(data.get("value", []))

    def list_datasets(self, workspace_id: str) -> list[dict]:
        data = self._req("GET", f"{PBI_BASE}/groups/{workspace_id}/datasets")
        return list(data.get("value", []))

    # --- DAX execution --------------------------------------------------------
    def execute_query(self, workspace_id: str, dataset_id: str, dax: str) -> dict:
        url = f"{PBI_BASE}/groups/{workspace_id}/datasets/{dataset_id}/executeQueries"
        payload = {
            "queries": [{"query": dax}],
            "serializerSettings": {"includeNulls": True},
        }
        data = self._req("POST", url, json=payload)
        return dict(data)

    def list_tables(self, workspace_id: str, dataset_id: str) -> list[str]:
        """Best-effort table list via INFO.VIEW.TABLES()."""
        try:
            data = self.execute_query(workspace_id, dataset_id, "EVALUATE INFO.VIEW.TABLES()")
            rows = data.get("results", [{}])[0].get("tables", [{}])[0].get("rows", [])
            names = []
            for r in rows:
                name = r.get("Name") or r.get("[Name]") or r.get("Table")
                if name:
                    names.append(str(name))
            return names
        except Exception:  # noqa: BLE001
            return []

    def sample_rows(self, workspace_id: str, dataset_id: str, table: str, top_n: int = 20) -> dict:
        dax = f"EVALUATE TOPN({top_n}, '{table}')"
        return self.execute_query(workspace_id, dataset_id, dax)

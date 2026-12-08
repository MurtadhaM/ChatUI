import type {
  ChatMessage,
  Conversation,
  DatasetInfo,
  DriveInfo,
  DriveItem,
  HealthInfo,
  KnowledgeInfo,
  MeInfo,
  PBIQueryResult,
  SettingsInfo,
  SiteInfo,
  SourceItem,
  SyncResult,
  WorkspaceInfo,
} from './types';

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    if (res.status === 401) {
      window.dispatchEvent(new CustomEvent('chatui:unauth'));
    }
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      msg = (body && (body.error || body.detail)) || JSON.stringify(body).slice(0, 300);
    } catch {
      /* keep status text */
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

const post = (url: string, body?: unknown): Promise<Response> =>
  fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

export const api = {
  me: (): Promise<MeInfo> => fetch('/auth/me').then((r) => j<MeInfo>(r)),

  health: (): Promise<HealthInfo> => fetch('/api/health').then((r) => j<HealthInfo>(r)),

  settings: (): Promise<SettingsInfo> => fetch('/api/settings').then((r) => j<SettingsInfo>(r)),
  updateSettings: (body: { llm_provider: string; provider_config: Record<string, string>; llm_temperature?: number }): Promise<SettingsInfo> =>
    post('/api/settings', body).then((r) => j<SettingsInfo>(r)),

  conversations: (): Promise<Conversation[]> =>
    fetch('/api/conversations').then((r) => j<Conversation[]>(r)),
  postChat: (message: string, conversationId: number | null): Promise<{ conversation_id: number; reply: string; sources: SourceItem[] }> =>
    post('/api/chat', { message, conversation_id: conversationId }).then((r) =>
      j<{ conversation_id: number; reply: string; sources: SourceItem[] }>(r),
    ),
  messages: (id: number): Promise<ChatMessage[]> =>
    fetch(`/api/conversations/${id}/messages`).then((r) => j<ChatMessage[]>(r)),
  deleteConversation: (id: number): Promise<unknown> =>
    fetch(`/api/conversations/${id}`, { method: 'DELETE' }).then((r) => j<unknown>(r)),

  knowledgeFiles: (): Promise<KnowledgeInfo> =>
    fetch('/api/knowledge/files').then((r) => j<KnowledgeInfo>(r)),
  scanKnowledge: (): Promise<{ queued: number; removed: number }> =>
    post('/api/knowledge/scan').then((r) => j<{ queued: number; removed: number }>(r)),
  setKnowledgeFolder: (path: string): Promise<{ folder: string }> =>
    post('/api/knowledge/set-folder', { path }).then((r) => j<{ folder: string }>(r)),
  searchKnowledge: (q: string): Promise<unknown[]> =>
    fetch(`/api/knowledge/search?q=${encodeURIComponent(q)}`).then((r) => j<unknown[]>(r)),

  spSites: (q: string): Promise<SiteInfo[]> =>
    fetch(`/api/sharepoint/sites?q=${encodeURIComponent(q)}`).then((r) => j<SiteInfo[]>(r)),
  spDrives: (siteId: string): Promise<DriveInfo[]> =>
    fetch(`/api/sharepoint/sites/${encodeURIComponent(siteId)}/drives`).then((r) => j<DriveInfo[]>(r)),
  spItems: (driveId: string, path: string): Promise<DriveItem[]> =>
    fetch(
      `/api/sharepoint/drives/${encodeURIComponent(driveId)}/items?path=${encodeURIComponent(path)}`,
    ).then((r) => j<DriveItem[]>(r)),
  spSync: (body: {
    site_id?: string;
    site_name?: string;
    drive_id?: string;
    folder_path?: string;
    site_query?: string;
  }): Promise<SyncResult> => post('/api/sharepoint/sync', body).then((r) => j<SyncResult>(r)),

  pbiWorkspaces: (): Promise<WorkspaceInfo[]> =>
    fetch('/api/powerbi/workspaces').then((r) => j<WorkspaceInfo[]>(r)),
  pbiDatasets: (workspaceId: string): Promise<DatasetInfo[]> =>
    fetch(`/api/powerbi/workspaces/${encodeURIComponent(workspaceId)}/datasets`).then((r) =>
      j<DatasetInfo[]>(r),
    ),
  pbiReports: (workspaceId: string): Promise<DatasetInfo[]> =>
    fetch(`/api/powerbi/workspaces/${encodeURIComponent(workspaceId)}/reports`).then((r) =>
      j<DatasetInfo[]>(r),
    ),
  pbiQuery: (body: { dax: string; dataset_id?: string | null; workspace_id?: string | null }): Promise<PBIQueryResult> =>
    post('/api/powerbi/query', body).then((r) => j<PBIQueryResult>(r)),
};

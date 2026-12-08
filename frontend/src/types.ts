export interface MeInfo {
  authenticated: boolean;
  required?: boolean;
  sso_configured?: boolean;
  name?: string;
  email?: string;
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
  message_count?: number;
}

export interface SourceItem {
  name: string;
  section?: string | null;
  path?: string;
  source_type?: string;
  snippet?: string;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  sources?: SourceItem[];
  pending?: boolean;
}

export interface KnowledgeFile {
  id: number;
  name: string;
  path: string;
  source_type: string;
  ext: string;
  size: number;
  status: string;
  error?: string | null;
  chunks: number;
  last_indexed?: string | null;
}

export interface KnowledgeStats {
  files: number;
  indexed: number;
  errors: number;
  chunks: number;
}

export interface KnowledgeInfo {
  files: KnowledgeFile[];
  stats: KnowledgeStats;
  folder: string;
}

export interface HealthInfo {
  status: string;
  app: string;
  llm_provider: string;
  azure_configured: boolean;
  knowledge_dir: string;
  knowledge: KnowledgeStats;
  watcher_running: boolean;
}

export interface SettingsInfo {
  llm_provider: string;
  providers: string[];
  provider_config: Record<string, string>;
  credential_set: Record<string, boolean>;
  llm_temperature: number;
  azure: { configured: boolean; tenant_id: string; client_id: string };
  knowledge_dir: string;
  sharepoint_site: string;
  powerbi_workspace_id: string;
}

export interface SiteInfo {
  id: string;
  displayName?: string;
  name?: string;
  webUrl?: string;
}

export interface DriveInfo {
  id: string;
  name?: string;
  displayName?: string;
}

export interface DriveItem {
  id: string;
  name: string;
  size: number;
  file?: Record<string, unknown>;
  folder?: Record<string, unknown>;
  lastModifiedDateTime?: string;
}

export interface WorkspaceInfo {
  id: string;
  name: string;
}

export interface DatasetInfo {
  id: string;
  name: string;
  configuredBy?: string;
}

export interface PBIQueryResult {
  workspace_id: string;
  dataset_id: string;
  rows: Record<string, unknown>[];
  error?: string;
}

export interface SyncResult {
  site?: string;
  folder?: string;
  downloaded?: number;
  skipped?: number;
  errors?: string[];
  error?: string;
}

export type ChatEvent =
  | { type: 'conversation'; conversation_id: number }
  | { type: 'delta'; text: string }
  | { type: 'tool'; name: string; arguments?: Record<string, unknown> }
  | { type: 'tool_result'; name: string; summary?: string }
  | { type: 'sources'; sources: SourceItem[] }
  | { type: 'error'; message: string }
  | { type: 'done' };

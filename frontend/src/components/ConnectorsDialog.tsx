import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Badge,
  Button,
  Dialog,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Dropdown,
  Option,
  Input,
  Spinner,
  Tab,
  TabList,
  Textarea,
  type OptionOnSelectData,
  type ToastIntent,
} from '@fluentui/react-components';
import { api } from '../api';
import type {
  DatasetInfo,
  DriveInfo,
  DriveItem,
  KnowledgeInfo,
  PBIQueryResult,
  SiteInfo,
  SyncResult,
  WorkspaceInfo,
} from '../types';

export type Notify = (intent: ToastIntent, title: string, body?: string) => void;

const FILE_ICON_COLORS: Record<string, string> = {
  excel: 'var(--co-tip)',
  slides: 'var(--chart-1)',
  word: 'var(--chart-4)',
  pdf: 'var(--co-caution)',
  image: 'var(--chart-5)',
  cloud: 'var(--chart-2)',
  code: 'var(--chart-3)',
};

function knowledgeFileIcon(ext: string, sourceType: string): { name: string; color: string } {
  const e = (ext ?? '').toLowerCase();
  if (sourceType === 'sharepoint') return { name: 'bi-cloud', color: FILE_ICON_COLORS.cloud };
  if (['xlsx', 'xls', 'csv', 'tsv'].includes(e)) return { name: 'bi-file-earmark-excel', color: FILE_ICON_COLORS.excel };
  if (['pptx', 'ppt'].includes(e)) return { name: 'bi-file-earmark-slides', color: FILE_ICON_COLORS.slides };
  if (['docx', 'doc'].includes(e)) return { name: 'bi-file-earmark-word', color: FILE_ICON_COLORS.word };
  if (e === 'pdf') return { name: 'bi-file-earmark-pdf', color: FILE_ICON_COLORS.pdf };
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg'].includes(e)) return { name: 'bi-file-earmark-image', color: FILE_ICON_COLORS.image };
  if (['eml', 'msg'].includes(e)) return { name: 'bi-envelope', color: FILE_ICON_COLORS.word };
  if (['zip', '7z', 'rar', 'gz', 'tar'].includes(e)) return { name: 'bi-file-earmark-zip', color: FILE_ICON_COLORS.pdf };
  if (['py', 'js', 'ts', 'tsx', 'java', 'cs', 'json', 'yaml', 'xml', 'html', 'css', 'sh'].includes(e))
    return { name: 'bi-file-earmark-code', color: FILE_ICON_COLORS.code };
  if (['exe', 'dll', 'bin', 'dat'].includes(e)) return { name: 'bi-file-earmark-binary', color: FILE_ICON_COLORS.pdf };
  return { name: 'bi-file-earmark-text', color: 'var(--ink-3)' };
}

function KnowledgeFileIcon({ ext, sourceType }: { ext: string; sourceType: string }) {
  const icon = knowledgeFileIcon(ext, sourceType);
  return (
    <i
      className={`bi ${icon.name}`}
      style={{ fontSize: 15, color: icon.color }}
      aria-hidden="true"
    />
  );
}

interface ConnectorsDialogProps {
  open: boolean;
  defaultWorkspaceId?: string;
  onClose: () => void;
  notify: Notify;
  onKnowledgeChanged: () => void;
}

type TabValue = 'knowledge' | 'sharepoint' | 'powerbi';

export function ConnectorsDialog(props: ConnectorsDialogProps) {
  const [tab, setTab] = useState<TabValue>('knowledge');

  return (
    <Dialog open={props.open} onOpenChange={(_, d) => !d.open && props.onClose()} modalType="non-modal">
      <DialogSurface style={{ maxWidth: 980, width: '94vw' }}>
        <DialogBody>
          <DialogTitle
            action={
              <Button
                appearance="subtle"
                icon={<i className="bi bi-x-lg" style={{ fontSize: 17 }} aria-hidden="true" />}
                aria-label="Close"
                onClick={props.onClose}
              />
            }
          >
            Knowledge sources
          </DialogTitle>
          <DialogContent style={{ maxHeight: '72vh', overflowY: 'auto' }}>
            <TabList
              selectedValue={tab}
              onTabSelect={(_, d) => setTab(d.value as TabValue)}
              style={{ marginBottom: 4 }}
            >
              <Tab value="knowledge" icon={<i className="bi bi-folder2-open" style={{ fontSize: 16 }} aria-hidden="true" />}>
                Local folder
              </Tab>
              <Tab value="sharepoint" icon={<i className="bi bi-cloud" style={{ fontSize: 16 }} aria-hidden="true" />}>
                SharePoint
              </Tab>
              <Tab value="powerbi" icon={<i className="bi bi-bar-chart-line" style={{ fontSize: 16 }} aria-hidden="true" />}>
                Power BI
              </Tab>
            </TabList>

            {tab === 'knowledge' && (
              <KnowledgePanel notify={props.notify} onChanged={props.onKnowledgeChanged} />
            )}
            {tab === 'sharepoint' && (
              <SharePointPanel notify={props.notify} onChanged={props.onKnowledgeChanged} />
            )}
              {tab === 'powerbi' && <PowerBIPanel notify={props.notify} defaultWorkspaceId={props.defaultWorkspaceId} />}
          </DialogContent>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/* ------------------------------------------------------------ Knowledge -- */
function KnowledgePanel({ notify, onChanged }: { notify: Notify; onChanged: () => void }) {
  const [info, setInfo] = useState<KnowledgeInfo | null>(null);
  const [folderInput, setFolderInput] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.knowledgeFiles();
      setInfo(data);
      setFolderInput((prev) => prev || data.folder);
    } catch (err) {
      /* silent poll */
      void err;
    }
  }, []);

  useEffect(() => {
    void load();
    const t = window.setInterval(() => void load(), 4000);
    return () => window.clearInterval(t);
  }, [load]);

  const applyFolder = async () => {
    setBusy(true);
    try {
      await api.setKnowledgeFolder(folderInput);
      notify('success', 'Folder updated', 'Files are being scanned and indexed.');
      await load();
      onChanged();
    } catch (err) {
      notify('error', 'Could not set folder', String(err));
    } finally {
      setBusy(false);
    }
  };

  const scanNow = async () => {
    setBusy(true);
    try {
      const res = await api.scanKnowledge();
      notify('success', 'Scan complete', `${res.queued} queued for indexing, ${res.removed} removed.`);
      await load();
      onChanged();
    } catch (err) {
      notify('error', 'Scan failed', String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="panel">
      <div className="panel-toolbar">
        <Input
          value={folderInput}
          onChange={(_, d) => setFolderInput(d.value)}
          placeholder="Absolute path of the folder to watch..."
          style={{ flex: 1, minWidth: 260 }}
        />
        <Button onClick={applyFolder} disabled={busy}>
          Apply
        </Button>
        <Button appearance="primary" onClick={scanNow} disabled={busy}>
          Scan now
        </Button>
      </div>

      {info && (
        <div className="kpi-row">
          <div className="kpi">
            <div className="v">{info.stats.indexed}</div>
            <div className="l">Indexed files</div>
          </div>
          <div className="kpi">
            <div className="v">{info.stats.chunks}</div>
            <div className="l">Knowledge chunks</div>
          </div>
          <div className="kpi">
            <div className="v">{info.stats.errors}</div>
            <div className="l">Errors</div>
          </div>
          <div className="kpi" style={{ minWidth: 220 }}>
            <div className="v" style={{ fontSize: 13, fontWeight: 400 }} title={info.folder}>
              {info.folder}
            </div>
            <div className="l">Watched folder (auto-updates)</div>
          </div>
        </div>
      )}

      <div className="list-box" style={{ maxHeight: 320 }}>
        {info?.files.length === 0 && <div className="dim" style={{ padding: 8 }}>No files indexed yet.</div>}
        {info?.files.map((f) => (
          <div key={f.id} className="row-item" style={{ cursor: 'default' }}>
            <KnowledgeFileIcon ext={f.ext} sourceType={f.source_type} />
            <span className="grow" title={f.path}>
              {f.name}
              {f.chunks > 0 && <span className="dim"> · {f.chunks} chunks</span>}
            </span>
            <span className="dim">{f.source_type}</span>
            <Badge
              appearance="filled"
              color={f.status === 'indexed' ? 'success' : f.status === 'error' ? 'danger' : 'warning'}
            >
              {f.status}
            </Badge>
          </div>
        ))}
        {info?.files
          .filter((f) => f.status === 'error' && f.error)
          .map((f) => (
            <div key={`err-${f.id}`} className="error-text" style={{ padding: '0 10px 6px' }}>
              {f.name}: {f.error}
            </div>
          ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------ SharePoint -- */
function SharePointPanel({ notify, onChanged }: { notify: Notify; onChanged: () => void }) {
  const [q, setQ] = useState('');
  const [sites, setSites] = useState<SiteInfo[]>([]);
  const [site, setSite] = useState<SiteInfo | null>(null);
  const [drives, setDrives] = useState<DriveInfo[]>([]);
  const [drive, setDrive] = useState<DriveInfo | null>(null);
  const [path, setPath] = useState('');
  const [items, setItems] = useState<DriveItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [result, setResult] = useState<SyncResult | null>(null);
  const [error, setError] = useState('');

  const search = async () => {
    setLoading(true);
    setError('');
    setSite(null);
    setDrive(null);
    setItems([]);
    try {
      setSites(await api.spSites(q));
    } catch (err) {
      setSites([]);
      setError(String(err));
    } finally {
      setLoading(false);
    }
  };

  const pickSite = async (s: SiteInfo) => {
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const ds = await api.spDrives(s.id);
      setSite(s);
      setDrives(ds);
      setDrive(ds.length === 1 ? ds[0] : null);
      setPath('');
      setItems([]);
      if (ds.length === 1) await loadItems(ds[0].id, '');
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  };

  const pickDrive = async (d: DriveInfo) => {
    setDrive(d);
    setPath('');
    await loadItems(d.id, '');
  };

  const loadItems = async (driveId: string, folderPath: string) => {
    setLoading(true);
    setError('');
    try {
      setItems(await api.spItems(driveId, folderPath));
    } catch (err) {
      setItems([]);
      setError(String(err));
    } finally {
      setLoading(false);
    }
  };

  const enterFolder = (name: string) => {
    const next = path ? `${path}/${name}` : name;
    setPath(next);
    if (drive) void loadItems(drive.id, next);
  };

  const upOneLevel = () => {
    if (!drive) return;
    const segs = path.split('/').filter(Boolean);
    segs.pop();
    const next = segs.join('/');
    setPath(next);
    void loadItems(drive.id, next);
  };

  const sync = async () => {
    if (!site) return;
    setSyncing(true);
    setResult(null);
    setError('');
    try {
      const res = await api.spSync({
        site_id: site.id,
        site_name: site.displayName ?? site.name ?? '',
        drive_id: drive?.id,
        folder_path: path,
      });
      setResult(res);
      if (res.error) {
        notify('error', 'Sync failed', res.error);
      } else {
        notify(
          'success',
          'Folder synced',
          `${res.downloaded ?? 0} file(s) downloaded and indexed.`,
        );
        onChanged();
      }
    } catch (err) {
      setError(String(err));
      notify('error', 'Sync failed', String(err));
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="panel">
      <div className="panel-toolbar">
        <Input
          value={q}
          onChange={(_, d) => setQ(d.value)}
          placeholder="Search SharePoint sites by name..."
          style={{ flex: 1, minWidth: 240 }}
          onKeyDown={(e) => e.key === 'Enter' && void search()}
        />
        <Button appearance="primary" icon={<i className="bi bi-search" style={{ fontSize: 16 }} aria-hidden="true" />} onClick={search} disabled={loading}>
          Search
        </Button>
        {site && (
          <Button appearance="primary" onClick={sync} disabled={syncing || !drive}>
            {syncing ? 'Syncing...' : `Sync this folder${path ? ` (${path})` : ''}`}
          </Button>
        )}
      </div>

      {loading && <Spinner size="tiny" />}
      {error && <div className="error-text">{error}</div>}
      {result && !result.error && (
        <div className="ok-text">
          Synced '{result.folder}' from '{result.site}': {result.downloaded} downloaded and
          indexed, {result.skipped} skipped, {result.errors?.length ?? 0} errors.
          {result.errors && result.errors.length > 0 && (
            <div style={{ color: 'var(--colorPaletteRedForeground1)' }}>
              {result.errors.slice(0, 5).map((e, i) => (
                <div key={i}>- {e}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {!site && sites.length > 0 && (
        <div className="list-box">
          {sites.map((s) => (
            <button key={s.id} className="row-item" onClick={() => void pickSite(s)}>
              <i className="bi bi-cloud" style={{ fontSize: 15 }} aria-hidden="true" />
              <span className="grow">{s.displayName ?? s.name ?? s.id}</span>
              <span className="dim">{s.webUrl}</span>
            </button>
          ))}
        </div>
      )}

      {site && drives.length > 1 && !drive && (
        <div>
          <div className="dim" style={{ marginBottom: 6 }}>
            Document libraries in '{site.displayName ?? site.name}':
          </div>
          <div className="list-box">
            {drives.map((d) => (
              <button key={d.id} className="row-item" onClick={() => void pickDrive(d)}>
                <i className="bi bi-folder2-open" style={{ fontSize: 15 }} aria-hidden="true" />
                <span className="grow">{d.name ?? d.displayName ?? d.id}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {site && drive && (
        <>
          <div className="panel-toolbar">
            <Button
              icon={<i className="bi bi-arrow-left" style={{ fontSize: 16 }} aria-hidden="true" />}
              onClick={upOneLevel}
              disabled={!path || loading}
              aria-label="Up one level"
            />
            <span className="grow" style={{ fontSize: 13 }}>
              <b>{site.displayName ?? site.name}</b>
              {' / '}
              {drive.name ?? drive.displayName}
              {path ? ` / ${path}` : ''}
            </span>
            <Button icon={<i className="bi bi-folder2-open" style={{ fontSize: 16 }} aria-hidden="true" />} onClick={() => drive && void pickDrive(drive)} disabled={loading}>
              Refresh
            </Button>
          </div>
          <div className="list-box">
            {items.filter((i) => i.folder).map((i) => (
              <button key={i.id} className="row-item" onClick={() => enterFolder(i.name)}>
                <i className="bi bi-folder2-open" style={{ fontSize: 15 }} aria-hidden="true" />
                <span className="grow">{i.name}</span>
              </button>
            ))}
            {items.filter((i) => i.file).map((i) => (
              <div key={i.id} className="row-item" style={{ cursor: 'default' }}>
                <i className="bi bi-file-earmark-text" style={{ fontSize: 15 }} aria-hidden="true" />
                <span className="grow">{i.name}</span>
                <span className="dim">{formatSize(i.size)}</span>
              </div>
            ))}
            {items.length === 0 && !loading && (
              <div className="dim" style={{ padding: 8 }}>
                This folder is empty.
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

/* -------------------------------------------------------------- Power BI -- */
function PowerBIPanel({ notify, defaultWorkspaceId }: { notify: Notify; defaultWorkspaceId?: string }) {
  const [workspaces, setWorkspaces] = useState<WorkspaceInfo[]>([]);
  const [ws, setWs] = useState<WorkspaceInfo | null>(null);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [reports, setReports] = useState<DatasetInfo[]>([]);
  const [dataset, setDataset] = useState<DatasetInfo | null>(null);
  const [dax, setDax] = useState("EVALUATE INFO.VIEW.TABLES()");
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      setLoading(true);
      setError('');
      try {
        const wss = await api.pbiWorkspaces();
        setWorkspaces(wss);
        if (wss.length > 0) {
            await pickWorkspace(wss.find((w) => w.id === defaultWorkspaceId) ?? wss[0]);
        }
      } catch (err) {
        setError(String(err));
      } finally {
        setLoading(false);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pickWorkspace = async (w: WorkspaceInfo) => {
    setLoading(true);
    setError('');
    setWs(w);
    setRows([]);
    setDatasets([]);
    setReports([]);
    setDataset(null);
    try {
      const [ds, rs] = await Promise.all([api.pbiDatasets(w.id), api.pbiReports(w.id)]);
      setDatasets(ds);
      setReports(rs);
      setDataset(ds[0] ?? null);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  };

  const run = async () => {
    if (!ws || !dataset || !dax.trim()) return;
    setRunning(true);
    setError('');
    try {
      const res: PBIQueryResult = await api.pbiQuery({
        dax: dax.trim(),
        dataset_id: dataset.id,
        workspace_id: ws.id,
      });
      if (res.error) {
        setError(res.error);
        setRows([]);
        notify('error', 'Query failed', res.error);
      } else {
        setRows(res.rows);
        notify('success', 'Query executed', `${res.rows.length} row(s) returned.`);
      }
    } catch (err) {
      setError(String(err));
      setRows([]);
    } finally {
      setRunning(false);
    }
  };

  const datasetOptions = useMemo(
    () => datasets.map((d) => ({ label: d.name, id: d.id })),
    [datasets],
  );

  const onDatasetSelect = (_: unknown, data: OptionOnSelectData) => {
    const match = datasets.find((d) => d.id === data.optionValue);
    setDataset(match ?? null);
    setRows([]);
    setError('');
  };

  const columns = useMemo(() => {
    const cols: string[] = [];
    for (const r of rows.slice(0, 8)) {
      for (const k of Object.keys(r)) {
        if (!cols.includes(k)) cols.push(k);
      }
    }
    return cols;
  }, [rows]);

  return (
    <div className="panel">
      <div className="panel-toolbar">
        <Dropdown
          placeholder={workspaces.length ? 'Select workspace' : 'No workspaces available'}
          aria-label="Power BI workspace"
          disabled={loading || running}
          value={ws ? ws.name : ''}
          selectedOptions={ws ? [ws.id] : []}
          onOptionSelect={(_, d) => {
            const match = workspaces.find((w) => w.id === d.optionValue);
            if (match) void pickWorkspace(match);
          }}
          style={{ minWidth: 220 }}
        >
          {workspaces.map((w) => (
            <Option key={w.id} value={w.id}>
              {w.name}
            </Option>
          ))}
        </Dropdown>
        <Dropdown
          aria-label="Power BI semantic model"
          disabled={loading || running || !datasets.length}
          placeholder={datasets.length ? 'Select semantic model' : 'No semantic models'}
          value={dataset ? dataset.name : ''}
          selectedOptions={dataset ? [dataset.id] : []}
          onOptionSelect={onDatasetSelect}
          style={{ minWidth: 220 }}
        >
          {datasetOptions.map((d) => (
            <Option key={d.id} value={d.id}>
              {d.label}
            </Option>
          ))}
        </Dropdown>
        {loading && <Spinner size="tiny" />}
      </div>

      {reports.length > 0 && (
        <div className="dim">
          Reports: {reports.slice(0, 6).map((r) => r.name).join(', ')}
          {reports.length > 6 ? ` +${reports.length - 6} more` : ''}
        </div>
      )}

      <Textarea
        value={dax}
        onChange={(_, d) => setDax(d.value)}
        resize="vertical"
        style={{ fontFamily: "'Cascadia Code', Consolas, monospace", minHeight: 84 }}
        placeholder="EVALUATE TOPN(20, 'YourTable')"
        aria-label="DAX query"
      />
      <div className="panel-toolbar">
          <Button appearance="primary" icon={<i className="bi bi-play-fill" style={{ fontSize: 16 }} aria-hidden="true" />} onClick={run} disabled={loading || running || !dataset || !dax.trim()}>
          {running ? 'Running...' : 'Run DAX'}
        </Button>
        <Button onClick={() => setDax("EVALUATE INFO.VIEW.TABLES()")} disabled={running}>
          Use tables sample
        </Button>
      </div>

      {error && <div className="error-text">{error}</div>}

      {rows.length > 0 && (
        <div className="result-box">
          <table className="grid-table">
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c}>{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  {columns.map((c) => (
                    <td key={c} title={cellText(r[c])}>
                      {cellText(r[c])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!error && rows.length === 0 && !loading && (
        <div className="dim">
          Pick a workspace and dataset, then run a DAX query. Example:{' '}
          <code>EVALUATE TOPN(20, 'Sales')</code>
        </div>
      )}
    </div>
  );
}

function cellText(v: unknown): string {
  if (v === null || v === undefined) return '';
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}

function formatSize(bytes: number): string {
  if (!bytes) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

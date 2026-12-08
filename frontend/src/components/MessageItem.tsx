import { useContext, useState } from 'react';
import { Button, Dialog, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Tooltip } from '@fluentui/react-components';
import { FileCatalogContext } from '../fileLinks';
import { Reply } from './Reply';
import { SparkLogo } from './SparkLogo';
import type { ChatMessage, SourceItem } from '../types';

const bi = (name: string, size = 13) => (
  <i className={`bi ${name}`} style={{ fontSize: size }} aria-hidden="true" />
);

function sourceIcon(s: SourceItem) {
  const ext = (s.name.split('.').pop() ?? '').toLowerCase();
  if (s.source_type === 'sharepoint') return bi('bi-cloud', 14);
  if (['xlsx', 'xls', 'csv', 'tsv'].includes(ext)) return bi('bi-file-earmark-excel');
  if (['pptx', 'ppt'].includes(ext)) return bi('bi-file-earmark-slides');
  if (['docx', 'doc'].includes(ext)) return bi('bi-file-earmark-word');
  if (ext === 'pdf') return bi('bi-file-earmark-pdf');
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg'].includes(ext)) return bi('bi-file-earmark-image');
  if (['eml', 'msg'].includes(ext)) return bi('bi-envelope');
  if (['zip', '7z', 'rar', 'gz', 'tar'].includes(ext)) return bi('bi-file-earmark-zip');
  if (['py', 'js', 'ts', 'tsx', 'java', 'cs', 'json', 'yaml', 'xml', 'html', 'css', 'sh'].includes(ext))
    return bi('bi-file-earmark-code');
  if (['exe', 'dll', 'bin', 'dat'].includes(ext)) return bi('bi-file-earmark-binary');
  return bi('bi-file-earmark-text');
}

export function MessageItem({ message, question }: { message: ChatMessage; question?: string }) {
  const [copied, setCopied] = useState(false);
  const [selected, setSelected] = useState<SourceItem | null>(null);

  const catalog = useContext(FileCatalogContext);
  const selectedUrl = selected && catalog.url(selected.name, selected);

  if (message.role === 'user') {
    return (
      <div className="msg-user">
        <div className="msg-user-bubble">{message.content}</div>
      </div>
    );
  }

  const retrieval = message.content.startsWith("Here's what your indexed files say about **");
  const attachments = (message.sources ?? []).filter(source => {
    const heading = 'From `' + source.name + '`' + (source.section ? ' (' + source.section + ')' : '') + ':';
    return !retrieval || !message.content.includes('\n' + heading + '\n- ');
  });

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <div className="msg-assistant">
      <div className="assistant-avatar">
        <SparkLogo size={20} />
      </div>
      <div className="assistant-body">
        <Reply text={message.content || '…'} sources={message.sources ?? []} onSource={setSelected} question={question} />

        {attachments.length > 0 && (
          <div className="source-row" aria-label="Retrieved sources" role="group">
            {attachments.map((s, i) => (
              <button
                key={`${s.name}-${s.section ?? i}`}
                className="source-chip"
                onClick={() => setSelected(s)}
                title={s.path ?? s.name}
              >
                {sourceIcon(s)}
                <span className="name">
                  {s.name}
                  {s.section ? ` · ${s.section}` : ''}
                </span>
              </button>
            ))}
          </div>
        )}

        {!message.pending && (
          <div className="msg-actions">
            <Tooltip content="Copy answer" relationship="label">
              <Button
                appearance="subtle"
                size="small"
                icon={bi(copied ? 'bi-clipboard-check' : 'bi-clipboard', 15)}
                onClick={copy}
                aria-label="Copy answer"
              />
            </Tooltip>
          </div>
        )}
      </div>

      <Dialog
        open={selected !== null}
        onOpenChange={(_, d) => {
          if (!d.open) setSelected(null);
        }}
      >
        <DialogSurface style={{ maxWidth: 620 }}>
          <DialogBody>
            <DialogTitle>{selected?.name}</DialogTitle>
            <DialogContent>
              <div className="dim" style={{ marginBottom: 10 }}>
                {selected?.path}
                {selected?.section ? ` — ${selected.section}` : ''}
              </div>
              <div
                style={{
                  background: 'var(--colorNeutralBackground3)',
                  borderRadius: 10,
                  padding: 14,
                  fontSize: 13,
                  lineHeight: 1.6,
                  whiteSpace: 'pre-wrap',
                  maxHeight: 320,
                  overflowY: 'auto',
                }}
              >
                {selected?.snippet || '(no preview)'}
              </div>
              <div className="dim" style={{ marginTop: 10, display: 'flex', gap: 6, alignItems: 'center' }}>
                <i className="bi bi-info-circle" style={{ fontSize: 13 }} aria-hidden="true" /> First matching
                excerpt from the indexed file.
              </div>
            </DialogContent>
            <DialogActions>
              {selectedUrl && (
                <Button as="a" href={selectedUrl} target="_blank" rel="noreferrer">Open file</Button>
              )}
              <Button appearance="primary" onClick={() => setSelected(null)}>
                Close
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}

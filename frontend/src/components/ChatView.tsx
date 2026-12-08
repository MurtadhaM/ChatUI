import { useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { FileCatalogContext, fileCatalog } from '../fileLinks';
import type { KnowledgeFile } from '../types';
import { MessageItem } from './MessageItem';
import { Composer } from './Composer';
import { SparkLogo } from './SparkLogo';
import type { UseChat } from '../hooks/useChat';

const TOOL_LABELS: Record<string, string> = {
  search_knowledge: 'Searching your knowledge base',
  list_knowledge_files: 'Listing indexed files',
  sharepoint_search_sites: 'Searching SharePoint sites',
  sharepoint_sync_folder: 'Syncing SharePoint folder',
  powerbi_list_workspaces: 'Listing Power BI workspaces',
  powerbi_list_datasets: 'Listing Power BI datasets',
  powerbi_list_reports: 'Listing Power BI reports',
  powerbi_query: 'Running Power BI query',
};

interface Suggestion {
  icon: React.ReactNode;
  title: string;
  desc: string;
  prompt: string;
}

const bi = (name: string, size = 18) => (
  <i className={`bi ${name}`} style={{ fontSize: size }} aria-hidden="true" />
);

const SUGGESTIONS: Suggestion[] = [
  {
    icon: bi('bi-search'),
    title: 'Search my documents',
    desc: 'Find answers across every indexed file',
    prompt: 'Search my knowledge base for ',
  },
  {
    icon: bi('bi-bar-chart-line'),
    title: 'Ask Power BI',
    desc: 'List workspaces, datasets or run a DAX query',
    prompt: 'List my Power BI workspaces and datasets',
  },
  {
    icon: bi('bi-cloud-arrow-down'),
    title: 'Sync SharePoint',
    desc: 'Pull a document folder into your knowledge base',
    prompt: 'Find SharePoint sites matching ',
  },
  {
    icon: bi('bi-file-earmark-text'),
    title: 'Summarize a document',
    desc: 'Condense any indexed file into key points',
    prompt: 'Summarize the key points in ',
  },
];

interface ChatViewProps {
  chat: UseChat;
  indexedCount?: number;
  composerValue: string;
  onComposerChange: (v: string) => void;
  onOpenSources: () => void;
}

export function ChatView(props: ChatViewProps) {
  const { chat } = props;
  const [files, setFiles] = useState<KnowledgeFile[]>([]);
  const catalog = useMemo(() => fileCatalog(files), [files]);
  useEffect(() => {
    if (chat.streaming) return;
    let current = true;
    api.knowledgeFiles().then(info => {
      if (current) setFiles(info.files);
    }).catch(() => { /* The answer remains readable when the index is offline. */ });
    return () => { current = false; };
  }, [chat.streaming, props.indexedCount]);
  const empty = chat.messages.length === 0;

  const send = () => {
    if (props.composerValue.trim()) {
      chat.send(props.composerValue);
      props.onComposerChange('');
    }
  };

  return (
    <FileCatalogContext.Provider value={catalog}>
      <div className="chat-scroll">
        {empty ? (
          <div className="chat-column">
            <div className="hero">
              <SparkLogo size={56} />
              <h1 className="hero-title">How can I help you today?</h1>
              <p className="hero-sub">
                Ask about your documents, SharePoint sites and Power BI data — indexed and
                connected in one place.
              </p>
              <div className="starters">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s.title}
                    className="starter"
                    onClick={() => props.onComposerChange(s.prompt)}
                  >
                    <span className="starter-icon">{s.icon}</span>
                    <span>
                      <span className="starter-title">{s.title}</span>
                      <span className="starter-desc">{s.desc}</span>
                    </span>
                    <i className="bi bi-arrow-up-right starter-arrow" aria-hidden="true" />
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="chat-column">
            {chat.messages.map((m, i) => (
              <MessageItem
                key={i}
                message={m}
                question={chat.messages[i - 1]?.role === 'user' ? chat.messages[i - 1].content : undefined}
              />
            ))}
          </div>
        )}
      </div>

      <div style={{ flex: 'none', padding: '0 24px 4px' }}>
        <div style={{ maxWidth: 800, margin: '0 auto', display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {chat.activeTools.map((t) => (
            <span key={t} className="tool-chip">
              {TOOL_LABELS[t] ?? t}...
            </span>
          ))}
        </div>
      </div>

      <Composer
        value={props.composerValue}
        onChange={props.onComposerChange}
        onSend={send}
        disabled={chat.streaming}
        onOpenSources={props.onOpenSources}
      />
    </FileCatalogContext.Provider>
  );
}

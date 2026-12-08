import { Button, Tooltip } from '@fluentui/react-components';
import { SparkLogo } from './SparkLogo';
import type { Conversation, HealthInfo } from '../types';

interface SidebarProps {
  conversations: Conversation[];
  activeId: number | null;
  health: HealthInfo | null;
  collapsed: boolean;
  onSelect: (id: number) => void;
  onNew: () => void;
  onDelete: (id: number) => void;
  onOpenSources: () => void;
  onOpenSettings: () => void;
}

export function Sidebar(props: SidebarProps) {
  const stats = props.health?.knowledge;
  return (
    <aside aria-hidden={props.collapsed} className={`sidebar${props.collapsed ? ' collapsed' : ''}`}>
      <div className="sidebar-header">
        <SparkLogo size={22} />
        <span>ChatUI</span>
      </div>

      <button className="new-chat" onClick={props.onNew}>
        <i className="bi bi-plus-lg" style={{ fontSize: 17 }} aria-hidden="true" />
        New chat
      </button>

      <nav className="sidebar-list" aria-label="Chat history">
        {props.conversations.map((c) => (
          <div
            key={c.id}
            role="button"
            tabIndex={0}
            className={`conv-item${props.activeId === c.id ? ' active' : ''}`}
            onClick={() => props.onSelect(c.id)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                props.onSelect(c.id);
              }
            }}
          >
            <i className="bi bi-chat-dots" style={{ fontSize: 15 }} aria-hidden="true" />
            <span className="conv-title" title={c.title}>
              {c.title}
            </span>
            <span
              role="button"
              tabIndex={0}
              className="conv-delete"
              onClick={(e) => {
                e.stopPropagation();
                props.onDelete(c.id);
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.stopPropagation();
                  props.onDelete(c.id);
                }
              }}
            >
              <Tooltip content="Delete chat" relationship="label">
                <Button
                  appearance="subtle"
                  size="small"
                  icon={<i className="bi bi-trash3" style={{ fontSize: 14 }} aria-hidden="true" />}
                  aria-label="Delete chat"
                />
              </Tooltip>
            </span>
          </div>
        ))}
        {props.conversations.length === 0 && (
          <div className="dim" style={{ padding: '8px 10px' }}>
            No conversations yet
          </div>
        )}
      </nav>

      <div className="sidebar-footer">
        {stats && (
          <>
            <div className="stat-line">
              <span>
                <i className="bi bi-files" style={{ fontSize: 12, marginRight: 6 }} aria-hidden="true" />
                Indexed files
              </span>
              <b>{stats.indexed}</b>
            </div>
            <div className="stat-line">
              <span>
                <i className="bi bi-stack" style={{ fontSize: 12, marginRight: 6 }} aria-hidden="true" />
                Knowledge chunks
              </span>
              <b>{stats.chunks}</b>
            </div>
          </>
        )}
        <Button
          icon={<i className="bi bi-boxes" style={{ fontSize: 16 }} aria-hidden="true" />}
          onClick={props.onOpenSources}
        >
          Knowledge sources
        </Button>
      </div>
    </aside>
  );
}

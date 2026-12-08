import { useCallback, useEffect, useState } from 'react';
import { Button, Spinner, Toaster, Tooltip, useToastController } from '@fluentui/react-components';
import { api } from './api';
import { useChat } from './hooks/useChat';
import { ChatView } from './components/ChatView';
import { ConnectorsDialog, type Notify } from './components/ConnectorsDialog';
import { SettingsDialog } from './components/SettingsDialog';
import { SignInPage } from './components/SignInPage';
import { Sidebar } from './components/Sidebar';
import { SparkLogo } from './components/SparkLogo';
import type { Conversation, HealthInfo, MeInfo, SettingsInfo } from './types';

interface AppProps {
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
}

const PROVIDER_LABELS: Record<string, string> = {
  offline: 'Local retrieval engine',
  azure_openai: 'Azure OpenAI',
  openai: 'OpenAI',
  anthropic: 'Claude',
  yuxor: 'Yuxor (Claude)',
  ollama: 'Ollama · local',
};

export default function App({ theme, onToggleTheme }: AppProps) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [settingsInfo, setSettingsInfo] = useState<SettingsInfo | null>(null);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [connectorsOpen, setConnectorsOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => window.matchMedia('(max-width: 700px)').matches);
  const [composerValue, setComposerValue] = useState('');
  const [me, setMe] = useState<MeInfo | null>(null);
  const { dispatchToast } = useToastController('chatui-toasts');

  const notify: Notify = useCallback(
    (intent, title, body) => {
      dispatchToast(
        <div>
          <b>{title}</b>
          {body ? <div style={{ fontSize: 12.5 }}>{body}</div> : null}
        </div>,
        { intent, timeout: 5000 },
      );
    },
    [dispatchToast],
  );

  const refreshMe = useCallback(async () => {
    try {
      setMe(await api.me());
    } catch {
      // backend unreachable - show the app shell; API calls will surface the error
      setMe({ authenticated: true });
    }
  }, []);

  useEffect(() => {
    void refreshMe();
    const onUnauth = () => setMe({ authenticated: false });
    window.addEventListener('chatui:unauth', onUnauth);
    return () => window.removeEventListener('chatui:unauth', onUnauth);
  }, [refreshMe]);

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await api.conversations());
    } catch {
      /* backend offline */
    }
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      setHealth(await api.health());
      setSettingsInfo(await api.settings());
    } catch {
      /* backend offline */
    }
  }, []);

  useEffect(() => {
    void refreshConversations();
    void refreshHealth();
  }, [refreshConversations, refreshHealth]);

  const chat = useChat((id) => {
    setActiveId(id);
    void refreshConversations();
  });

  const selectConversation = async (id: number) => {
    setActiveId(id);
    await chat.loadConversation(id);
  };

  const newChat = () => {
    setActiveId(null);
    chat.newChat();
    setComposerValue('');
  };

  const deleteConversation = async (id: number) => {
    try {
      await api.deleteConversation(id);
      if (activeId === id) {
        newChat();
      }
      void refreshConversations();
    } catch {
      /* ignore */
    }
  };

  if (me === null) {
    return (
      <div className={`app-root ${theme}`}>
        <div className="boot-splash">
          <SparkLogo size={44} />
          <Spinner size="medium" label="Starting ChatUI..." />
        </div>
      </div>
    );
  }

  if (!me.authenticated) {
    return (
      <div className={`app-root ${theme}`}>
        <SignInPage ssoConfigured={me.sso_configured !== false} />
        <Button
          className="signin-theme"
          appearance="subtle"
          icon={<i className={`bi ${theme === 'dark' ? 'bi-sun' : 'bi-moon-stars'}`} aria-hidden="true" />}
          aria-label="Toggle theme"
          onClick={onToggleTheme}
        />
      </div>
    );
  }

  return (
    <div className={`app-root ${theme}`}>
      <Toaster toasterId="chatui-toasts" position="top" />
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        health={health}
        collapsed={sidebarCollapsed}
        onSelect={(id) => void selectConversation(id)}
        onNew={newChat}
        onDelete={(id) => void deleteConversation(id)}
        onOpenSources={() => setConnectorsOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      {!sidebarCollapsed && (
        <button className="nav-backdrop" aria-label="Close navigation" onClick={() => setSidebarCollapsed(true)} />
      )}
      <div className="main">
        <header className="topbar">
          <Tooltip content="Toggle navigation" relationship="label">
            <Button
              appearance="subtle"
              icon={<i className="bi bi-list" style={{ fontSize: 18 }} aria-hidden="true" />}
              aria-label="Toggle navigation"
              onClick={() => setSidebarCollapsed((v) => !v)}
            />
          </Tooltip>
          <div className="topbar-title">
            <SparkLogo size={19} />
            <span>ChatUI</span>
          </div>
          <div className="topbar-spacer" />
          <span
            className="provider-chip"
            title={
              health?.llm_provider === 'offline'
                ? 'No LLM key configured — answers come from the built-in retrieval engine. Add a key in Settings.'
                : 'Active answer engine'
            }
          >
            {health ? (PROVIDER_LABELS[health.llm_provider] ?? health.llm_provider) : 'connecting...'}
          </span>
          <span className="user-chip" title={me.email || me.name}>
            <i className="bi bi-person-circle" style={{ fontSize: 16 }} aria-hidden="true" />
            <span className="user-chip-name">{me.name || me.email || 'Signed in'}</span>
          </span>
          <Tooltip content="Sign out" relationship="label">
            <Button
              appearance="subtle"
              icon={<i className="bi bi-box-arrow-right" style={{ fontSize: 16 }} aria-hidden="true" />}
              aria-label="Sign out"
              onClick={() => {
                window.location.href = '/auth/logout';
              }}
            />
          </Tooltip>
          <Tooltip content={theme === 'dark' ? 'Light mode' : 'Dark mode'} relationship="label">
            <Button
              appearance="subtle"
              icon={
                <i
                  className={`bi ${theme === 'dark' ? 'bi-sun' : 'bi-moon-stars'}`}
                  style={{ fontSize: 16 }}
                  aria-hidden="true"
                />
              }
              aria-label="Toggle theme"
              onClick={onToggleTheme}
            />
          </Tooltip>
          <Tooltip content="Settings" relationship="label">
            <Button
              appearance="subtle"
              icon={<i className="bi bi-gear" style={{ fontSize: 16 }} aria-hidden="true" />}
              aria-label="Settings"
              onClick={() => setSettingsOpen(true)}
            />
          </Tooltip>
        </header>

        <ChatView
          chat={chat}
          indexedCount={health?.knowledge?.indexed}
          composerValue={composerValue}
          onComposerChange={setComposerValue}
          onOpenSources={() => setConnectorsOpen(true)}
        />
      </div>

      <ConnectorsDialog
        defaultWorkspaceId={settingsInfo?.powerbi_workspace_id}
        open={connectorsOpen}
        onClose={() => setConnectorsOpen(false)}
        notify={notify}
        onKnowledgeChanged={() => {
          void refreshHealth();
          void refreshConversations();
        }}
      />

      <SettingsDialog
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        settings={settingsInfo}
        notify={notify}
        onSaved={() => void refreshHealth()}
      />
    </div>
  );
}

import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type { ChatEvent, ChatMessage } from '../types';

export interface UseChat {
  messages: ChatMessage[];
  streaming: boolean;
  activeTools: string[];
  conversationId: number | null;
  send: (text: string) => void;
  loadConversation: (id: number) => Promise<void>;
  newChat: () => void;
}

export function useChat(onConversationCreated?: (id: number) => void): UseChat {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [activeTools, setActiveTools] = useState<string[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const pendingRef = useRef<string[]>([]);
  const convIdRef = useRef<number | null>(null);
  const onCreatedRef = useRef(onConversationCreated);
  onCreatedRef.current = onConversationCreated;

  function handleEvent(ev: ChatEvent) {
    const patchPending = (patch: (m: ChatMessage) => ChatMessage) => {
      setMessages((prev) => {
        const next = [...prev];
        for (let i = next.length - 1; i >= 0; i--) {
          if (next[i].role === 'assistant' && next[i].pending) {
            next[i] = patch(next[i]);
            break;
          }
        }
        return next;
      });
    };
    switch (ev.type) {
      case 'conversation':
        convIdRef.current = ev.conversation_id;
        setConversationId(ev.conversation_id);
        onCreatedRef.current?.(ev.conversation_id);
        break;
      case 'delta':
        patchPending((m) => ({ ...m, content: m.content + ev.text }));
        break;
      case 'tool':
        setActiveTools((prev) => (prev.includes(ev.name) ? prev : [...prev, ev.name]));
        break;
      case 'tool_result':
        setActiveTools((prev) => prev.filter((n) => n !== ev.name));
        break;
      case 'sources':
        patchPending((m) => ({ ...m, sources: ev.sources }));
        break;
      case 'error':
        patchPending((m) => ({ ...m, content: `${m.content}\n\n**Error:** ${ev.message}` }));
        break;
      case 'done':
        patchPending((m) => ({ ...m, pending: false }));
        setStreaming(false);
        setActiveTools([]);
        break;
      default:
        break;
    }
  }

  function ensureSocket(): WebSocket | null {
    if (wsRef.current && wsRef.current.readyState <= WebSocket.OPEN) {
      return wsRef.current;
    }
    try {
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const ws = new WebSocket(`${proto}//${window.location.host}/ws/chat`);
      ws.onopen = () => {
        const queued = pendingRef.current;
        pendingRef.current = [];
        queued.forEach((p) => ws.send(p));
      };
      ws.onmessage = (e) => {
        try {
          handleEvent(JSON.parse(String(e.data)) as ChatEvent);
        } catch {
          /* ignore malformed frames */
        }
      };
      ws.onclose = () => {
        wsRef.current = null;
      };
      ws.onerror = () => {
        /* onclose will follow */
      };
      wsRef.current = ws;
      return ws;
    } catch {
      return null;
    }
  }

  useEffect(() => {
    ensureSocket();
    return () => {
      wsRef.current?.close();
      wsRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function restFallback(text: string) {
    try {
      const res = await api.postChat(text, convIdRef.current);
      convIdRef.current = res.conversation_id;
      setConversationId(res.conversation_id);
      onCreatedRef.current?.(res.conversation_id);
      setMessages((prev) => {
        const next = [...prev];
        for (let i = next.length - 1; i >= 0; i--) {
          if (next[i].role === 'assistant' && next[i].pending) {
            next[i] = { role: 'assistant', content: res.reply, sources: res.sources };
            break;
          }
        }
        return next;
      });
    } catch (err) {
      handleEvent({ type: 'error', message: String(err) });
    } finally {
      handleEvent({ type: 'done' });
    }
  }

  function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || streaming) {
      return;
    }
    setMessages((prev) => [
      ...prev,
      { role: 'user', content: trimmed },
      { role: 'assistant', content: '', pending: true },
    ]);
    setStreaming(true);
    const payload = JSON.stringify({ message: trimmed, conversation_id: convIdRef.current });
    const ws = ensureSocket();
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(payload);
    } else if (ws && ws.readyState === WebSocket.CONNECTING) {
      pendingRef.current.push(payload);
    } else {
      void restFallback(trimmed);
    }
  }

  async function loadConversation(id: number) {
    try {
      const msgs = await api.messages(id);
      convIdRef.current = id;
      setConversationId(id);
      setMessages(
        msgs.map((m) => ({ role: m.role, content: m.content, sources: m.sources ?? [] })),
      );
    } catch (err) {
      console.error(err);
    }
  }

  function newChat() {
    convIdRef.current = null;
    setConversationId(null);
    setMessages([]);
    setActiveTools([]);
    setStreaming(false);
  }

  return {
    messages,
    streaming,
    activeTools,
    conversationId,
    send,
    loadConversation,
    newChat,
  };
}

import { getStoredTokens } from './client';

const rawEnvWs = import.meta.env.VITE_WS_BASE_URL;
export const WS_BASE_URL = (
  rawEnvWs === undefined
    ? 'ws://localhost:8000'
    : rawEnvWs === ''
      ? typeof window !== 'undefined'
        ? `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`
        : 'ws://localhost:8000'
      : String(rawEnvWs)
).replace(/\/+$/, '');

export interface WsMessage<T = Record<string, unknown>> {
  event: string;
  data: T;
}

export interface WsConnectionOptions<T = Record<string, unknown>> {
  path: string;
  onMessage: (msg: WsMessage<T>) => void;
  onStatusChange?: (status: 'connecting' | 'open' | 'reconnecting' | 'closed' | 'denied') => void;
}

export function connectAuthorizedSocket<T = Record<string, unknown>>({
  path,
  onMessage,
  onStatusChange,
}: WsConnectionOptions<T>): () => void {
  let closedManually = false;
  let attempt = 0;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let socket: WebSocket | null = null;

  const connect = () => {
    if (closedManually) return;
    const tokens = getStoredTokens();
    if (!tokens?.access) {
      onStatusChange?.('denied');
      return;
    }

    onStatusChange?.(attempt === 0 ? 'connecting' : 'reconnecting');
    const cleanPath = path.startsWith('/') ? path : `/${path}`;
    socket = new WebSocket(`${WS_BASE_URL}${cleanPath}`, ['bearer', tokens.access]);

    socket.onopen = () => {
      attempt = 0;
      onStatusChange?.('open');
    };

    socket.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as WsMessage<T>;
        onMessage(parsed);
      } catch {
        // Ignore malformed payloads
      }
    };

    socket.onclose = (event) => {
      if (closedManually) {
        onStatusChange?.('closed');
        return;
      }
      if (event.code === 4001 || event.code === 4003) {
        onStatusChange?.('denied');
        return;
      }
      const delayMs = Math.min(30_000, 1000 * 2 ** attempt);
      attempt += 1;
      onStatusChange?.('reconnecting');
      retryTimer = setTimeout(connect, delayMs);
    };
  };

  connect();

  return () => {
    closedManually = true;
    if (retryTimer) clearTimeout(retryTimer);
    if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
      socket.close(1000, 'client_unmount');
    }
    onStatusChange?.('closed');
  };
}

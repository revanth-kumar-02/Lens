export interface RunEventPayload {
  type: 'connected' | 'status' | 'stage_update' | 'done' | 'error';
  stage?: string;
  status?: string;
  run_id?: string;
  message?: string;
  keys?: string[];
}

export type SseConnectionState = 'connecting' | 'open' | 'reconnecting' | 'closed';

interface SubscribeOptions {
  onEvent: (event: RunEventPayload) => void;
  onStateChange?: (state: SseConnectionState) => void;
  maxRetries?: number;
}

export function subscribeRunEvents(runId: string, options: SubscribeOptions): () => void {
  const { onEvent, onStateChange, maxRetries = 5 } = options;
  let closedByCaller = false;
  let isTerminal = false;
  let attempt = 0;
  let es: EventSource | null = null;
  let timer: ReturnType<typeof setTimeout> | null = null;

  const connect = () => {
    if (closedByCaller || isTerminal) return;
    onStateChange?.(attempt === 0 ? 'connecting' : 'reconnecting');

    es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events`);
    es.onopen = () => {
      attempt = 0;
      onStateChange?.('open');
    };

    es.onmessage = (msg) => {
      try {
        const parsed = JSON.parse(msg.data) as RunEventPayload;
        onEvent(parsed);
        if (parsed.type === 'done' || parsed.type === 'error') {
          isTerminal = true;
          es?.close();
          onStateChange?.('closed');
        }
      } catch {
        // Ignore malformed keep-alive payloads
      }
    };

    es.onerror = () => {
      es?.close();
      if (closedByCaller || isTerminal) return;
      if (attempt >= maxRetries) {
        onStateChange?.('closed');
        return;
      }
      const delayMs = Math.min(1000 * 2 ** attempt, 10_000);
      attempt += 1;
      onStateChange?.('reconnecting');
      timer = setTimeout(connect, delayMs);
    };
  };

  connect();

  return () => {
    closedByCaller = true;
    if (timer) clearTimeout(timer);
    es?.close();
    onStateChange?.('closed');
  };
}

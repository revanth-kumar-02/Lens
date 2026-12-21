export interface RunEventPayload {
  type: 'connected' | 'status' | 'stage_update' | 'done' | 'error';
  stage?: string;
  status?: string;
  run_id?: string;
  message?: string;
  keys?: string[];
}

export function subscribeRunEvents(
  runId: string,
  onEvent: (event: RunEventPayload) => void,
  onError?: () => void,
): () => void {
  const es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events`);
  es.onmessage = (msg) => {
    try {
      const parsed = JSON.parse(msg.data) as RunEventPayload;
      onEvent(parsed);
    } catch {
      // Ignore malformed keep-alive payloads
    }
  };
  es.onerror = () => {
    onError?.();
  };
  return () => es.close();
}

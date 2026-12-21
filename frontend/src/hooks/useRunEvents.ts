import { useEffect, useState } from 'react';
import {
  subscribeRunEvents,
  type RunEventPayload,
  type SseConnectionState,
} from '../services/events/sseClient';

interface UseRunEventsResult {
  events: RunEventPayload[];
  latestStage: string | null;
  connectionState: SseConnectionState;
  terminalStatus: string | null;
  errorMessage: string | null;
}

export function useRunEvents(runId: string | undefined, enabled = true): UseRunEventsResult {
  const [events, setEvents] = useState<RunEventPayload[]>([]);
  const [connectionState, setConnectionState] = useState<SseConnectionState>('closed');
  const [terminalStatus, setTerminalStatus] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!runId || !enabled || runId === 'demo') return;

    setEvents([]);
    setTerminalStatus(null);
    setErrorMessage(null);

    const unsubscribe = subscribeRunEvents(runId, {
      onStateChange: setConnectionState,
      onEvent: (ev) => {
        setEvents((prev) => [...prev, ev]);
        if (ev.type === 'done') {
          setTerminalStatus(ev.status ?? 'completed');
        } else if (ev.type === 'error') {
          setTerminalStatus('failed');
          setErrorMessage(ev.message ?? 'Research run failed.');
        }
      },
    });

    return unsubscribe;
  }, [runId, enabled]);

  const latestStage =
    [...events].reverse().find((ev) => ev.stage)?.stage ?? null;

  return { events, latestStage, connectionState, terminalStatus, errorMessage };
}

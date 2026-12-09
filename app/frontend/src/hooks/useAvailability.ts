import { useCallback, useEffect, useState } from 'react';
import { get } from '../api/client';
import type { Availability } from '../api/types';

export function useAvailability(eventId: string | null) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ eventId: string; data?: Availability; error?: unknown }>();
  useEffect(() => {
    if (!eventId) return;
    const controller = new AbortController();
    let inFlight = false;
    const load = async () => {
      if (inFlight || document.visibilityState === 'hidden') return;
      inFlight = true;
      try {
        const data = await get<Availability>(`/events/${eventId}/availability`, controller.signal);
        if (!controller.signal.aborted) setResult({ eventId, data });
      } catch (error) {
        if (!controller.signal.aborted)
          setResult((previous) => ({
            eventId,
            data: previous?.eventId === eventId ? previous.data : undefined,
            error,
          }));
      } finally {
        inFlight = false;
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 5000);
    const onVisibility = () => {
      if (document.visibilityState === 'visible') void load();
    };
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [eventId, revision]);
  const reload = useCallback(() => setRevision((n) => n + 1), []);
  return {
    data: result?.eventId === eventId ? result.data : undefined,
    error: result?.eventId === eventId ? result.error : undefined,
    reload,
  };
}

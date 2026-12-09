import { useCallback, useEffect, useState } from 'react';
import { get } from '../api/client';

export function useRemote<T>(path: string | null) {
  const [revision, setRevision] = useState(0);
  const key = `${path ?? ''}:${revision}`;
  const [result, setResult] = useState<{ key: string; data?: T; error?: unknown }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    get<T>(path, controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ key, data });
      },
      (error: unknown) => {
        if (!controller.signal.aborted) setResult({ key, error });
      },
    );
    return () => controller.abort();
  }, [path, key]);
  const reload = useCallback(() => setRevision((n) => n + 1), []);
  return {
    data: result?.key === key ? result.data : undefined,
    error: result?.key === key ? result.error : undefined,
    loading: path !== null && result?.key !== key,
    reload,
  };
}

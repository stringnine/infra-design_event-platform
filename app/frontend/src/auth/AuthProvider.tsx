import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { ApiError, get, post, resetCsrf, SESSION_EXPIRED } from '../api/client';
import type { User } from '../api/types';
import { AuthContext, type AuthValue } from './AuthContext';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<{ user: User | null; status: AuthValue['status'] }>({
    user: null,
    status: 'loading',
  });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    get<User>('/auth/me', controller.signal).then(
      (user) => {
        if (!controller.signal.aborted) setState({ user, status: 'ready' });
      },
      (error: unknown) => {
        if (!controller.signal.aborted)
          setState({
            user: null,
            status: error instanceof ApiError && error.status === 401 ? 'ready' : 'error',
          });
      },
    );
    return () => controller.abort();
  }, [revision]);
  useEffect(() => {
    const expire = () => {
      resetCsrf();
      setState({ user: null, status: 'ready' });
    };
    window.addEventListener(SESSION_EXPIRED, expire);
    return () => window.removeEventListener(SESSION_EXPIRED, expire);
  }, []);
  const login = useCallback(async (loginId: string, password: string) => {
    const result = await post<{ user: User; expiresAt: string }>('/auth/login', {
      loginId,
      password,
    });
    resetCsrf();
    setState({ user: result.user, status: 'ready' });
  }, []);
  const logout = useCallback(async () => {
    await post<void>('/auth/logout');
    resetCsrf();
    setState({ user: null, status: 'ready' });
  }, []);
  const reload = useCallback(() => {
    setState({ user: null, status: 'loading' });
    setRevision((n) => n + 1);
  }, []);
  return <AuthContext value={{ ...state, login, logout, reload }}>{children}</AuthContext>;
}

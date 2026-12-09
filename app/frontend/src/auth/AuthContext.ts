import { createContext } from 'react';
import type { User } from '../api/types';

export interface AuthValue {
  user: User | null;
  status: 'loading' | 'ready' | 'error';
  login: (loginId: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => void;
}
export const AuthContext = createContext<AuthValue | null>(null);

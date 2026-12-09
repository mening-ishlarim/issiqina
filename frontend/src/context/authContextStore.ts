import { createContext } from 'react';
import type { Courier, TokenPair, User } from '../api/types';

export interface AuthContextValue {
  user: User | null;
  courier: Courier | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  setSession: (tokens: TokenPair, user?: User | null) => Promise<void>;
  updateTokens: (tokens: TokenPair) => void;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

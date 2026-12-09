import {
  useCallback,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import {
  ApiError,
  apiRequest,
  getStoredTokens,
  setAuthExpiredHandler,
  setStoredTokens,
} from '../api/client';
import type { Courier, TokenPair, User } from '../api/types';
import { AuthContext } from './authContextStore';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [courier, setCourier] = useState<Courier | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getStoredTokens()));

  const clearSession = useCallback(() => {
    setStoredTokens(null);
    setUser(null);
    setCourier(null);
  }, []);

  const refreshUser = useCallback(async () => {
    const tokens = getStoredTokens();
    if (!tokens) {
      setUser(null);
      setCourier(null);
      setIsLoading(false);
      return;
    }

    try {
      const profile = await apiRequest<User>('/api/accounts/me/');
      setUser(profile);

      try {
        const courierProfile = await apiRequest<Courier>('/api/couriers/me/');
        setCourier(courierProfile);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setCourier(null);
        }
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearSession();
      }
    } finally {
      setIsLoading(false);
    }
  }, [clearSession]);

  useEffect(() => {
    setAuthExpiredHandler(() => {
      setUser(null);
      setCourier(null);
    });
    void refreshUser();
    return () => setAuthExpiredHandler(null);
  }, [refreshUser]);

  const setSession = useCallback(
    async (tokens: TokenPair, initialUser: User | null = null) => {
      setStoredTokens(tokens);
      if (initialUser) {
        setUser(initialUser);
      }
      await refreshUser();
    },
    [refreshUser],
  );

  const updateTokens = useCallback((tokens: TokenPair) => {
    setStoredTokens(tokens);
  }, []);

  const logout = useCallback(async () => {
    const tokens = getStoredTokens();
    try {
      if (tokens?.refresh) {
        await apiRequest('/api/accounts/logout/', {
          method: 'POST',
          body: { refresh: tokens.refresh },
        });
      }
    } catch {
      // Clear local session regardless of network errors
    } finally {
      clearSession();
    }
  }, [clearSession]);

  return (
    <AuthContext.Provider
      value={{
        user,
        courier,
        isAuthenticated: Boolean(user),
        isLoading,
        setSession,
        updateTokens,
        refreshUser,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

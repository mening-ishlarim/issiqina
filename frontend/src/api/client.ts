import i18n from '../i18n';
import type { SupportedLang, TokenPair } from './types';

const STORAGE_ACCESS = 'issiqina_access_token';
const STORAGE_REFRESH = 'issiqina_refresh_token';

const rawEnvApi = import.meta.env.VITE_API_BASE_URL;
export const API_BASE_URL = (
  rawEnvApi === undefined ? 'http://localhost:8000' : String(rawEnvApi)
).replace(/\/+$/, '');

export function getActiveLang(): SupportedLang {
  const lang = i18n.language?.slice(0, 2);
  if (lang === 'ru' || lang === 'en' || lang === 'uz') {
    return lang;
  }
  return 'uz';
}

export function getStoredTokens(): TokenPair | null {
  const access = localStorage.getItem(STORAGE_ACCESS);
  const refresh = localStorage.getItem(STORAGE_REFRESH);
  if (!access || !refresh) return null;
  return { access, refresh };
}

export function setStoredTokens(tokens: Partial<TokenPair> | null): void {
  if (!tokens) {
    localStorage.removeItem(STORAGE_ACCESS);
    localStorage.removeItem(STORAGE_REFRESH);
    return;
  }
  if (tokens.access) {
    localStorage.setItem(STORAGE_ACCESS, tokens.access);
  }
  if (tokens.refresh) {
    localStorage.setItem(STORAGE_REFRESH, tokens.refresh);
  }
}

export function buildMediaUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export class ApiError extends Error {
  status: number;
  fieldErrors: Record<string, string[]>;
  raw: unknown;

  constructor(
    status: number,
    message: string,
    fieldErrors: Record<string, string[]> = {},
    raw: unknown = null,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.fieldErrors = fieldErrors;
    this.raw = raw;
  }
}

function extractErrorPayload(
  status: number,
  data: unknown,
): { message: string; fieldErrors: Record<string, string[]> } {
  const fieldErrors: Record<string, string[]> = {};
  const fallbackByStatus: Record<number, string> = {
    400: i18n.t('errors.http400'),
    401: i18n.t('errors.http401'),
    403: i18n.t('errors.http403'),
    404: i18n.t('errors.http404'),
    429: i18n.t('errors.http429'),
  };

  if (data && typeof data === 'object' && !Array.isArray(data)) {
    const obj = data as Record<string, unknown>;
    if (typeof obj.detail === 'string' && obj.detail.trim()) {
      return { message: obj.detail, fieldErrors };
    }
    const collectedMessages: string[] = [];
    for (const [key, value] of Object.entries(obj)) {
      if (Array.isArray(value)) {
        const msgs = value.map((item) => String(item));
        if (key === 'non_field_errors' || key === 'detail') {
          collectedMessages.push(...msgs);
        } else {
          fieldErrors[key] = msgs;
          collectedMessages.push(...msgs);
        }
      } else if (typeof value === 'string') {
        if (key === 'non_field_errors' || key === 'detail') {
          collectedMessages.push(value);
        } else {
          fieldErrors[key] = [value];
          collectedMessages.push(value);
        }
      }
    }
    if (collectedMessages.length > 0) {
      return { message: collectedMessages[0], fieldErrors };
    }
  } else if (Array.isArray(data) && data.length > 0) {
    return { message: String(data[0]), fieldErrors };
  }

  return {
    message: fallbackByStatus[status] || i18n.t('errors.generic'),
    fieldErrors,
  };
}

let refreshPromise: Promise<string | null> | null = null;
let authExpiredHandler: (() => void) | null = null;

export function setAuthExpiredHandler(handler: (() => void) | null): void {
  authExpiredHandler = handler;
}

export async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  const tokens = getStoredTokens();
  if (!tokens?.refresh) {
    return null;
  }

  refreshPromise = (async () => {
    try {
      const lang = getActiveLang();
      const res = await fetch(`${API_BASE_URL}/${lang}/api/accounts/token/refresh/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh: tokens.refresh }),
      });

      if (!res.ok) {
        setStoredTokens(null);
        authExpiredHandler?.();
        return null;
      }

      const data = (await res.json()) as { access?: string; refresh?: string };
      if (!data.access) {
        setStoredTokens(null);
        authExpiredHandler?.();
        return null;
      }

      setStoredTokens({
        access: data.access,
        refresh: data.refresh || tokens.refresh,
      });
      return data.access;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export function resetRefreshStateForTests(): void {
  refreshPromise = null;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
  auth?: boolean;
  lang?: SupportedLang;
}

export function buildApiPath(
  path: string,
  query?: RequestOptions['query'],
  lang: SupportedLang = getActiveLang(),
): string {
  const cleanPath = path.startsWith('/api/') ? path : `/api/${path.replace(/^\/+/, '')}`;
  const pathWithLang = `/${lang}${cleanPath}`;
  const params = new URLSearchParams();
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== '') {
        params.set(k, String(v));
      }
    }
  }
  const qs = params.toString();
  return `${API_BASE_URL}${pathWithLang}${qs ? `?${qs}` : ''}`;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { method = 'GET', body, query, auth = true, lang = getActiveLang() } = options;
  const url = buildApiPath(path, query, lang);

  const execute = async (accessToken: string | null): Promise<Response> => {
    const headers: Record<string, string> = {};
    let serializedBody: BodyInit | undefined;

    if (body instanceof FormData) {
      serializedBody = body;
    } else if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      serializedBody = JSON.stringify(body);
    }

    if (auth && accessToken) {
      headers.Authorization = `Bearer ${accessToken}`;
    }

    return fetch(url, {
      method,
      headers,
      body: serializedBody,
    });
  };

  let tokens = auth ? getStoredTokens() : null;
  let response = await execute(tokens?.access || null);

  if (response.status === 401 && auth && tokens?.refresh) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      tokens = getStoredTokens();
      response = await execute(tokens?.access || newAccess);
    }
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get('content-type') || '';
  const data = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : null;

  if (!response.ok) {
    const { message, fieldErrors } = extractErrorPayload(response.status, data);
    throw new ApiError(response.status, message, fieldErrors, data);
  }

  return data as T;
}

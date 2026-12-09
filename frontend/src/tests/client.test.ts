import { describe, expect, it, vi } from 'vitest';
import i18n from '../i18n';
import {
  ApiError,
  apiRequest,
  buildApiPath,
  getStoredTokens,
  resetRefreshStateForTests,
  setStoredTokens,
} from '../api/client';

describe('API client', () => {
  it('prepends active language to API paths', async () => {
    await i18n.changeLanguage('ru');
    expect(buildApiPath('/api/restaurants/', { page: 2 })).toContain('/ru/api/restaurants/?page=2');

    await i18n.changeLanguage('en');
    expect(buildApiPath('/api/products/')).toContain('/en/api/products/');

    await i18n.changeLanguage('uz');
    expect(buildApiPath('/api/delivery/orders/')).toContain('/uz/api/delivery/orders/');
  });

  it('runs only one refresh request across concurrent 401 responses and stores rotated refresh token', async () => {
    resetRefreshStateForTests();
    setStoredTokens({ access: 'expired-access', refresh: 'old-refresh' });

    let refreshCount = 0;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/api/accounts/token/refresh/')) {
        refreshCount += 1;
        await new Promise((r) => setTimeout(r, 20));
        return new Response(
          JSON.stringify({ access: 'fresh-access', refresh: 'rotated-refresh' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      const headers = (init?.headers || {}) as Record<string, string>;
      if (headers.Authorization === 'Bearer fresh-access') {
        return new Response(JSON.stringify({ ok: true, url }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      return new Response(JSON.stringify({ detail: 'expired' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    vi.stubGlobal('fetch', fetchMock);

    const [a, b] = await Promise.all([
      apiRequest<{ ok: boolean }>('/api/accounts/me/'),
      apiRequest<{ ok: boolean }>('/api/delivery/orders/'),
    ]);

    expect(a.ok).toBe(true);
    expect(b.ok).toBe(true);
    expect(refreshCount).toBe(1);
    expect(getStoredTokens()).toEqual({
      access: 'fresh-access',
      refresh: 'rotated-refresh',
    });
  });

  it('maps 400, 403, 404 and 429 HTTP errors into ApiError', async () => {
    for (const code of [400, 403, 404, 429]) {
      vi.stubGlobal(
        'fetch',
        vi.fn(async () =>
          new Response(JSON.stringify({}), {
            status: code,
            headers: { 'Content-Type': 'application/json' },
          }),
        ),
      );
      await expect(apiRequest('/api/restaurants/', { auth: false })).rejects.toMatchObject({
        status: code,
      } satisfies Partial<ApiError>);
    }
  });
});

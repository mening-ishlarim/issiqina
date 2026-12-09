import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { getStoredTokens, setStoredTokens } from '../api/client';
import { AuthProvider } from '../context/AuthContext';
import { ThemeProvider } from '../context/ThemeContext';
import ProfilePage from '../pages/account/ProfilePage';

function renderProfile() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <ProfilePage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe('ProfilePage security flows', () => {
  it('stores rotated tokens after password change and runs 3-step email change', async () => {
    setStoredTokens({ access: 'old-access', refresh: 'old-refresh' });

    const calls: { url: string; body?: unknown }[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const body = init?.body && typeof init.body === 'string' ? JSON.parse(init.body) : undefined;
        calls.push({ url, body });

        if (url.endsWith('/api/accounts/me/')) {
          return new Response(
            JSON.stringify({
              id: 1,
              email: 'old@example.com',
              first_name: 'Ali',
              last_name: 'Valiyev',
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/me/')) {
          return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
        }
        if (url.endsWith('/api/accounts/change-password/')) {
          return new Response(
            JSON.stringify({
              detail: 'Updated',
              tokens: { access: 'new-access-tok', refresh: 'new-refresh-tok' },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/accounts/email-change/request/')) {
          return new Response(JSON.stringify({ detail: 'Old email code sent' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.endsWith('/api/accounts/email-change/new-email/')) {
          return new Response(
            JSON.stringify({ detail: 'New email code sent', new_email: 'new@example.com' }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/accounts/email-change/confirm/')) {
          return new Response(JSON.stringify({ detail: 'Confirmed' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
      }),
    );

    const user = userEvent.setup();
    renderProfile();

    await screen.findByText('old@example.com');

    // Change password and verify new tokens are saved
    await user.type(screen.getByLabelText(/Joriy parol/i), 'OldPass123!');
    await user.type(screen.getByLabelText(/^Yangi parol$/i), 'NewPass123!');
    await user.type(screen.getByLabelText(/Yangi parolni tasdiqlang/i), 'NewPass123!');

    const saveButtons = screen.getAllByRole('button', { name: /Saqlash/i });
    await user.click(saveButtons[1]);

    await waitFor(() => {
      expect(getStoredTokens()).toEqual({
        access: 'new-access-tok',
        refresh: 'new-refresh-tok',
      });
    });

    // 3-step email change
    await user.click(screen.getByRole('button', { name: /Eski emailga kod yuborish/i }));
    await user.type(await screen.findByLabelText(/Tasdiqlash kodi/i), '111222');
    await user.type(screen.getByLabelText(/Yangi email/i), 'new@example.com');
    await user.click(screen.getByRole('button', { name: /Eski kod va yangi email/i }));

    await user.type(await screen.findByLabelText(/Tasdiqlash kodi/i), '333444');
    await user.click(screen.getByRole('button', { name: /Yangi email kodini tasdiqlash/i }));

    expect(await screen.findByText(/Email manzilingiz yangilandi/i)).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith('/email-change/confirm/'))).toBe(true);
  });

  it('sends delete code and confirms account deletion with refresh blacklist', async () => {
    setStoredTokens({ access: 'acc-1', refresh: 'ref-1' });
    let deleteBody: Record<string, unknown> | null = null;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/api/accounts/me/')) {
          return new Response(
            JSON.stringify({ id: 2, email: 'del@example.com', first_name: 'A', last_name: 'B' }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/me/')) {
          return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
        }
        if (url.endsWith('/api/accounts/delete/request/')) {
          return new Response(JSON.stringify({ detail: 'Delete code sent' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.endsWith('/api/accounts/delete/confirm/')) {
          deleteBody = JSON.parse(String(init?.body || '{}'));
          return new Response(JSON.stringify({ detail: 'Account deleted' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.endsWith('/api/accounts/logout/')) {
          return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } });
        }
        return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
      }),
    );

    const user = userEvent.setup();
    renderProfile();
    await screen.findByText('del@example.com');

    await user.click(screen.getByRole('button', { name: /O'chirish kodini yuborish/i }));
    await user.type(await screen.findByLabelText(/Tasdiqlash kodi/i), '999888');
    await user.click(screen.getByRole('button', { name: /Akkountni o'chirishni tasdiqlash/i }));

    await waitFor(() => {
      expect(deleteBody).toEqual({ code: '999888', refresh: 'ref-1' });
      expect(getStoredTokens()).toBeNull();
    });
  });
});

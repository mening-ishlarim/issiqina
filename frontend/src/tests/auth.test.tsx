import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { ThemeProvider } from '../context/ThemeContext';
import PasswordResetPage from '../pages/auth/PasswordResetPage';

describe('4-step Password Reset Flow', () => {
  it('completes all 4 steps including reset_token and confirmation code', async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        calls.push(url);
        if (url.endsWith('/password-reset/request/')) {
          return new Response(
            JSON.stringify({ detail: 'Code 1 sent', email: 'user@example.com', next_step_url: '' }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/password-reset/verify/')) {
          return new Response(
            JSON.stringify({
              detail: 'Verified',
              email: 'user@example.com',
              reset_token: 'uuid-token-1',
              next_step_url: '',
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/password-reset/new-password/')) {
          return new Response(
            JSON.stringify({ detail: 'Code 2 sent', email: 'user@example.com' }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/password-reset/confirm/')) {
          return new Response(JSON.stringify({ detail: 'Password saved' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        return new Response('{}', { status: 404 });
      }),
    );

    const user = userEvent.setup();
    const qc = new QueryClient();

    render(
      <ThemeProvider>
        <QueryClientProvider client={qc}>
          <AuthProvider>
            <MemoryRouter>
              <PasswordResetPage />
            </MemoryRouter>
          </AuthProvider>
        </QueryClientProvider>
      </ThemeProvider>,
    );

    await user.type(screen.getByLabelText(/Email/i), 'user@example.com');
    await user.click(screen.getByRole('button', { name: /Keyingi/i }));

    await user.type(await screen.findByLabelText(/Tasdiqlash kodi/i), '123456');
    await user.click(screen.getByRole('button', { name: /Kodni tasdiqlash/i }));

    await user.type(await screen.findByLabelText(/^Yangi parol$/i), 'BrandNewPass123!');
    await user.type(screen.getByLabelText(/Yangi parolni tasdiqlang/i), 'BrandNewPass123!');
    await user.click(screen.getByRole('button', { name: /Keyingi/i }));

    await user.type(await screen.findByLabelText(/Tasdiqlash kodi/i), '654321');
    await user.click(screen.getByRole('button', { name: /Tasdiqlash/i }));

    expect(await screen.findByText(/Password saved/i)).toBeInTheDocument();
    expect(calls).toHaveLength(4);
  });
});

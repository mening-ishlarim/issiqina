import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { setStoredTokens } from '../api/client';
import { AuthProvider } from '../context/AuthContext';
import { CartProvider } from '../context/CartContext';
import { ThemeProvider } from '../context/ThemeContext';
import CheckoutPage from '../pages/customer/CheckoutPage';

vi.mock('../components/maps/LeafletMap', () => ({
  LeafletMap: () => <div data-testid="mock-map" />,
}));

describe('Checkout & Demo Payment UI', () => {
  it('displays server delivery fee and requires CVV only for Visa cards', async () => {
    setStoredTokens({ access: 'tok', refresh: 'ref' });

    const mockOrder = {
      id: 77,
      user: 1,
      user_email: 'user@example.com',
      restaurant: 1,
      restaurant_name: 'Osh Markazi',
      address: 'Toshkent, Chilonzor',
      latitude: '41.311100',
      longitude: '69.279700',
      phone_number: '+998901234567',
      note: null,
      status: 'awaiting_payment',
      payment_status: 'unpaid',
      subtotal_price: '45000.00',
      delivery_fee: '18900.00',
      total_price: '63900.00',
      payment_url: '/uz/api/delivery/orders/77/pay/',
      payment: {
        id: 5,
        amount: '63900.00',
        status: 'pending',
        card_brand: '',
        card_last4: '',
        paid_at: null,
        created_at: '2026-01-01T00:00:00Z',
      },
      assigned_courier: null,
      items: [],
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    };

    let paidPayload: Record<string, unknown> | null = null;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/api/accounts/me/')) {
          return new Response(JSON.stringify({ id: 1, email: 'user@example.com', first_name: 'A', last_name: 'B' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.endsWith('/api/couriers/me/')) {
          return new Response(JSON.stringify({ detail: 'Not found' }), {
            status: 404,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.endsWith('/api/delivery/orders/77/')) {
          return new Response(JSON.stringify(mockOrder), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.endsWith('/api/delivery/orders/77/pay/') && (!init?.method || init.method === 'GET')) {
          return new Response(
            JSON.stringify({
              order_id: 77,
              restaurant_name: 'Osh Markazi',
              payment: mockOrder.payment,
              rules: { visa_prefix: '4', visa_requires_cvv: true, other_requires_cvv: false },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/delivery/orders/77/pay/') && init?.method === 'POST') {
          paidPayload = JSON.parse(String(init.body));
          return new Response(
            JSON.stringify({
              detail: 'Paid',
              payment: { ...mockOrder.payment, status: 'paid' },
              order: { ...mockOrder, status: 'pending', payment_status: 'paid' },
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
      }),
    );

    const user = userEvent.setup();
    const qc = new QueryClient();

    render(
      <ThemeProvider>
        <QueryClientProvider client={qc}>
          <AuthProvider>
            <CartProvider>
              <MemoryRouter initialEntries={['/checkout?orderId=77']}>
                <Routes>
                  <Route path="/checkout" element={<CheckoutPage />} />
                  <Route path="/orders/:id" element={<div>Tracking Page</div>} />
                </Routes>
              </MemoryRouter>
            </CartProvider>
          </AuthProvider>
        </QueryClientProvider>
      </ThemeProvider>,
    );

    expect(await screen.findByText(/18.?900/)).toBeInTheDocument();
    expect(screen.getAllByText(/63.?900/).length).toBeGreaterThan(0);

    const cardInput = screen.getByLabelText(/Karta raqami/i);
    await user.type(cardInput, '8600 1234 5678 9012');
    expect(screen.queryByLabelText(/CVV/i)).not.toBeInTheDocument();

    await user.clear(cardInput);
    await user.type(cardInput, '4111 1111 1111 1111');
    const cvvInput = await screen.findByLabelText(/CVV/i);
    await user.type(cvvInput, '123');

    await user.click(screen.getByRole('button', { name: /To'lash/i }));
    expect(await screen.findByText('Tracking Page')).toBeInTheDocument();
    expect(paidPayload).toEqual({ card_number: '4111 1111 1111 1111', cvv: '123' });
  });
});

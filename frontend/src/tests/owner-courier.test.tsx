import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { setStoredTokens } from '../api/client';
import { AuthProvider } from '../context/AuthContext';
import { CartProvider } from '../context/CartContext';
import { ThemeProvider } from '../context/ThemeContext';
import { Navbar } from '../components/layout/Navbar';
import { ProtectedRoute } from '../components/layout/ProtectedRoute';
import OwnerDashboardPage from '../pages/owner/OwnerDashboardPage';
import CourierDashboardPage from '../pages/courier/CourierDashboardPage';

vi.mock('../components/maps/LeafletMap', () => ({
  LeafletMap: () => <div data-testid="mock-map" />,
}));

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <CartProvider>
            <MemoryRouter>{ui}</MemoryRouter>
          </CartProvider>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe('Owner & Courier flows', () => {
  it('hides Restoranim nav and blocks /owner when user lacks admin permission, then opens after approval', async () => {
    setStoredTokens({ access: 'cust-tok', refresh: 'cust-ref' });
    let approved = false;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/accounts/me/')) {
          return new Response(
            JSON.stringify({
              id: 7,
              email: 'cust@example.com',
              first_name: 'Cust',
              last_name: 'User',
              is_restaurant_owner: approved,
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/me/')) {
          return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
        }
        if (url.includes('/api/restaurants/mine/')) {
          return new Response(
            JSON.stringify({ count: 0, next: null, previous: null, results: [] }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.includes('/api/restaurants/categories/')) {
          return new Response(
            JSON.stringify({ count: 0, next: null, previous: null, results: [] }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
      }),
    );

    const view1 = wrap(
      <>
        <Navbar />
        <ProtectedRoute requireOwner>
          <OwnerDashboardPage />
        </ProtectedRoute>
      </>,
    );

    expect(
      await screen.findByText(/Restoranim bo'limidan foydalanish uchun admin ruxsati kerak/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Restoranim/i })).not.toBeInTheDocument();
    view1.unmount();

    approved = true;
    wrap(
      <>
        <Navbar />
        <ProtectedRoute requireOwner>
          <OwnerDashboardPage />
        </ProtectedRoute>
      </>,
    );

    expect(await screen.findByRole('link', { name: /Restoranim/i })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Yangi restoran qo'shish/i })).toBeInTheDocument();
  });

  it('loads owner restaurants from /mine/ and allows creating a restaurant', async () => {
    setStoredTokens({ access: 'owner-tok', refresh: 'owner-ref' });
    let created = false;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/api/accounts/me/')) {
          return new Response(
            JSON.stringify({
              id: 10,
              email: 'owner@example.com',
              first_name: 'Owner',
              last_name: 'One',
              is_restaurant_owner: true,
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/me/')) {
          return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
        }
        if (url.includes('/api/restaurants/mine/')) {
          return new Response(
            JSON.stringify({
              count: 1,
              next: null,
              previous: null,
              results: [
                {
                  id: 5,
                  owner: 10,
                  name: 'Chorsu Osh',
                  address: 'Chorsu 1',
                  phone_number: '+998901234567',
                  is_open: true,
                  is_currently_open: true,
                },
              ],
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.includes('/api/restaurants/categories/')) {
          return new Response(
            JSON.stringify({ count: 0, next: null, previous: null, results: [] }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/restaurants/') && init?.method === 'POST') {
          created = true;
          return new Response(
            JSON.stringify({ id: 6, name: 'Yangi Osh', address: 'Navoiy 2', phone_number: '+998901112233' }),
            { status: 201, headers: { 'Content-Type': 'application/json' } },
          );
        }
        return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
      }),
    );

    const user = userEvent.setup();
    wrap(<OwnerDashboardPage />);

    expect(await screen.findByText('Chorsu Osh')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Yangi restoran qo'shish/i }));
    await user.type(screen.getByLabelText(/Nomi \(UZ\)/i), 'Yangi Osh');
    await user.type(screen.getByLabelText(/Manzil \(UZ\)/i), 'Navoiy 2');
    await user.click(screen.getByRole('button', { name: /^Saqlash$/i }));

    await waitFor(() => {
      expect(created).toBe(true);
    });
  });

  it('shows pending approval state for unapproved couriers', async () => {
    setStoredTokens({ access: 'c-tok', refresh: 'c-ref' });

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith('/api/accounts/me/')) {
          return new Response(
            JSON.stringify({ id: 20, email: 'c@example.com', first_name: 'K', last_name: 'R' }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/me/')) {
          return new Response(
            JSON.stringify({
              id: 3,
              first_name: 'K',
              last_name: 'R',
              phone_number: '+998907771122',
              vehicle_type: 'scooter',
              is_approved: false,
              is_available: true,
              is_busy: false,
              created_at: '2026-01-01T00:00:00Z',
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
      }),
    );

    wrap(<CourierDashboardPage />);
    expect(await screen.findByText(/Arizangiz ko'rib chiqilmoqda/i)).toBeInTheDocument();
  });

  it('disables picked-up while order is not preparing and triggers delivered when picked_up', async () => {
    setStoredTokens({ access: 'c2-tok', refresh: 'c2-ref' });
    let assignmentStage: 'reserved' | 'picked_up' = 'reserved';
    const orderStatus = 'confirmed';
    let deliveredCalled = false;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith('/api/accounts/me/')) {
          return new Response(
            JSON.stringify({ id: 21, email: 'c2@example.com', first_name: 'K', last_name: 'R' }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/me/')) {
          return new Response(
            JSON.stringify({
              id: 4,
              first_name: 'K',
              last_name: 'R',
              phone_number: '+998907771122',
              vehicle_type: 'car',
              is_approved: true,
              is_available: true,
              is_busy: true,
              latitude: '41.300000',
              longitude: '69.240000',
              created_at: '2026-01-01T00:00:00Z',
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/deliveries/active/')) {
          return new Response(
            JSON.stringify({
              id: 99,
              order: 15,
              stage: assignmentStage,
              order_status: assignmentStage === 'picked_up' ? 'on_the_way' : orderStatus,
              restaurant_name: 'Osh Center',
              restaurant_address: 'Toshkent',
              customer_address: 'Chilonzor',
              customer_phone: '+998901112233',
              total_price: '55000.00',
              destination: {
                phase: 'to_restaurant',
                name: 'Osh Center',
                address: 'Toshkent',
                latitude: '41.310000',
                longitude: '69.250000',
                yandex_maps_url: 'https://yandex.com/maps/',
                google_maps_url: 'https://maps.google.com/',
              },
              assigned_at: '2026-01-01T00:00:00Z',
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.includes('/api/couriers/deliveries/?page=')) {
          return new Response(
            JSON.stringify({ count: 0, next: null, previous: null, results: [] }),
            { status: 200, headers: { 'Content-Type': 'application/json' } },
          );
        }
        if (url.endsWith('/api/couriers/deliveries/99/delivered/') && init?.method === 'POST') {
          deliveredCalled = true;
          return new Response(JSON.stringify({ id: 99, stage: 'delivered', order_status: 'delivered' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
      }),
    );

    wrap(<CourierDashboardPage />);

    const pickBtn = await screen.findByRole('button', { name: /Zakazni oldim/i });
    expect(pickBtn).toBeDisabled();

    // Switch stage to picked_up in a fresh render to verify delivered CTA
    assignmentStage = 'picked_up';
    const user = userEvent.setup();
    wrap(<CourierDashboardPage />);
    const deliveredButtons = await screen.findAllByRole('button', { name: /Yetkazib berdim/i });
    await user.click(deliveredButtons[0]);

    await waitFor(() => {
      expect(deliveredCalled).toBe(true);
    });
  });
});

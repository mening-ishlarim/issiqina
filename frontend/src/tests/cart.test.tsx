import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import { AuthProvider } from '../context/AuthContext';
import { CartProvider } from '../context/CartContext';
import { useCart } from '../context/useCart';
import { ThemeProvider } from '../context/ThemeContext';
import { AppLayout } from '../components/layout/ProtectedRoute';
import type { Product } from '../api/types';

function makeProduct(id: number, name: string, restaurant: number): Product {
  return {
    id,
    name,
    price: '30000.00',
    restaurant,
    restaurant_name: `Rest ${restaurant}`,
    category_name: 'Milliy',
    is_available: true,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  };
}

function CartProbe() {
  const { restaurantName, totalCount, addItem } = useCart();
  return (
    <div>
      <span data-testid="cart-count">{totalCount}</span>
      <span data-testid="cart-rest">{restaurantName}</span>
      <button onClick={() => addItem({ id: 1, name: 'Osh Markazi' }, makeProduct(10, 'Osh', 1))}>
        Add Rest 1
      </button>
      <button onClick={() => addItem({ id: 2, name: 'Burger House' }, makeProduct(20, 'Burger', 2))}>
        Add Rest 2
      </button>
    </div>
  );
}

describe('Single-restaurant cart', () => {
  it('prompts confirmation before replacing items from another restaurant', async () => {
    const user = userEvent.setup();
    const qc = new QueryClient();

    render(
      <ThemeProvider>
        <QueryClientProvider client={qc}>
          <AuthProvider>
            <CartProvider>
              <MemoryRouter>
                <AppLayout>
                  <CartProbe />
                </AppLayout>
              </MemoryRouter>
            </CartProvider>
          </AuthProvider>
        </QueryClientProvider>
      </ThemeProvider>,
    );

    await user.click(screen.getByText('Add Rest 1'));
    expect(screen.getByTestId('cart-count')).toHaveTextContent('1');
    expect(screen.getByTestId('cart-rest')).toHaveTextContent('Osh Markazi');

    await user.click(screen.getByText('Add Rest 2'));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByTestId('cart-rest')).toHaveTextContent('Osh Markazi');

    await user.click(screen.getByRole('button', { name: /Tozalash va qo'shish/i }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByTestId('cart-count')).toHaveTextContent('1');
    expect(screen.getByTestId('cart-rest')).toHaveTextContent('Burger House');
  });
});

import { createContext } from 'react';
import type { Product, Restaurant } from '../api/types';

export interface CartItem {
  product: Product;
  quantity: number;
}

export interface PendingSwitch {
  restaurant: Pick<Restaurant, 'id' | 'name'>;
  product: Product;
  quantity: number;
}

export interface CartContextValue {
  restaurantId: number | null;
  restaurantName: string;
  items: CartItem[];
  totalCount: number;
  subtotal: number;
  pendingSwitch: PendingSwitch | null;
  addItem: (
    restaurant: Pick<Restaurant, 'id' | 'name'>,
    product: Product,
    quantity?: number,
  ) => boolean;
  confirmSwitchRestaurant: () => void;
  cancelSwitchRestaurant: () => void;
  updateQuantity: (productId: number, quantity: number) => void;
  removeItem: (productId: number) => void;
  clearCart: () => void;
}

export const CartContext = createContext<CartContextValue | null>(null);

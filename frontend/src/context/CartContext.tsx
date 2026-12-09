import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import type { Product, Restaurant } from '../api/types';
import { CartContext, type CartItem, type PendingSwitch } from './cartContextStore';

export type { CartItem };

interface CartState {
  restaurantId: number | null;
  restaurantName: string;
  items: CartItem[];
}

const STORAGE_KEY = 'issiqina_cart';

function loadInitialCart(): CartState {
  if (typeof window === 'undefined') {
    return { restaurantId: null, restaurantName: '', items: [] };
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return { restaurantId: null, restaurantName: '', items: [] };
    const parsed = JSON.parse(raw) as CartState;
    if (!Array.isArray(parsed.items)) {
      return { restaurantId: null, restaurantName: '', items: [] };
    }
    return parsed;
  } catch {
    return { restaurantId: null, restaurantName: '', items: [] };
  }
}

export function CartProvider({ children }: { children: ReactNode }) {
  const [cart, setCart] = useState<CartState>(loadInitialCart);
  const [pendingSwitch, setPendingSwitch] = useState<PendingSwitch | null>(null);

  useEffect(() => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(cart));
  }, [cart]);

  const applyAdd = useCallback(
    (restaurant: Pick<Restaurant, 'id' | 'name'>, product: Product, quantity = 1) => {
      setCart((prev) => {
        const sameRestaurant = prev.restaurantId === null || prev.restaurantId === restaurant.id;
        const baseItems = sameRestaurant ? prev.items : [];
        const existing = baseItems.find((item) => item.product.id === product.id);
        const nextItems = existing
          ? baseItems.map((item) =>
              item.product.id === product.id
                ? { ...item, product, quantity: item.quantity + quantity }
                : item,
            )
          : [...baseItems, { product, quantity }];
        return {
          restaurantId: restaurant.id,
          restaurantName: restaurant.name || prev.restaurantName,
          items: nextItems,
        };
      });
    },
    [],
  );

  const addItem = useCallback(
    (restaurant: Pick<Restaurant, 'id' | 'name'>, product: Product, quantity = 1): boolean => {
      if (
        cart.restaurantId !== null &&
        cart.restaurantId !== restaurant.id &&
        cart.items.length > 0
      ) {
        setPendingSwitch({ restaurant, product, quantity });
        return false;
      }
      applyAdd(restaurant, product, quantity);
      return true;
    },
    [applyAdd, cart.items.length, cart.restaurantId],
  );

  const confirmSwitchRestaurant = useCallback(() => {
    if (!pendingSwitch) return;
    const { restaurant, product, quantity } = pendingSwitch;
    setCart({
      restaurantId: restaurant.id,
      restaurantName: restaurant.name || '',
      items: [{ product, quantity }],
    });
    setPendingSwitch(null);
  }, [pendingSwitch]);

  const cancelSwitchRestaurant = useCallback(() => {
    setPendingSwitch(null);
  }, []);

  const updateQuantity = useCallback((productId: number, quantity: number) => {
    setCart((prev) => {
      if (quantity <= 0) {
        const remaining = prev.items.filter((item) => item.product.id !== productId);
        return remaining.length > 0
          ? { ...prev, items: remaining }
          : { restaurantId: null, restaurantName: '', items: [] };
      }
      return {
        ...prev,
        items: prev.items.map((item) =>
          item.product.id === productId ? { ...item, quantity } : item,
        ),
      };
    });
  }, []);

  const removeItem = useCallback((productId: number) => {
    setCart((prev) => {
      const remaining = prev.items.filter((item) => item.product.id !== productId);
      return remaining.length > 0
        ? { ...prev, items: remaining }
        : { restaurantId: null, restaurantName: '', items: [] };
    });
  }, []);

  const clearCart = useCallback(() => {
    setCart({ restaurantId: null, restaurantName: '', items: [] });
  }, []);

  const totalCount = useMemo(
    () => cart.items.reduce((acc, item) => acc + item.quantity, 0),
    [cart.items],
  );

  const subtotal = useMemo(
    () =>
      cart.items.reduce(
        (acc, item) => acc + Number(item.product.price || 0) * item.quantity,
        0,
      ),
    [cart.items],
  );

  return (
    <CartContext.Provider
      value={{
        restaurantId: cart.restaurantId,
        restaurantName: cart.restaurantName,
        items: cart.items,
        totalCount,
        subtotal,
        pendingSwitch,
        addItem,
        confirmSwitchRestaurant,
        cancelSwitchRestaurant,
        updateQuantity,
        removeItem,
        clearCart,
      }}
    >
      {children}
    </CartContext.Provider>
  );
}

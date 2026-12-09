import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { CreditCard, LocateFixed, Minus, Plus, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest } from '../../api/client';
import type { Order, PayConfirmResponse, PayInfoResponse } from '../../api/types';
import { useAuth } from '../../context/useAuth';
import { useCart } from '../../context/useCart';
import { LeafletMap } from '../../components/maps/LeafletMap';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { EmptyState, ErrorState, SuccessBanner } from '../../components/ui/StateViews';

const checkoutSchema = z.object({
  address: z.string().min(2).max(255),
  phone_number: z.string().min(7).max(20),
  note: z.string().optional(),
  latitude: z.number().min(-90).max(90),
  longitude: z.number().min(-180).max(180),
});

type CheckoutForm = z.infer<typeof checkoutSchema>;

export default function CheckoutPage() {
  const { t } = useTranslation();
  const { isAuthenticated } = useAuth();
  const { restaurantId, restaurantName, items, subtotal, updateQuantity, removeItem, clearCart } =
    useCart();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const existingOrderId = searchParams.get('orderId');

  const [createdOrder, setCreatedOrder] = useState<Order | null>(null);
  const [payInfo, setPayInfo] = useState<PayInfoResponse | null>(null);
  const [cardNumber, setCardNumber] = useState('');
  const [cvv, setCvv] = useState('');
  const [paying, setPaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paidMessage, setPaidMessage] = useState<string | null>(null);

  const form = useForm<CheckoutForm>({
    resolver: zodResolver(checkoutSchema),
    defaultValues: {
      address: '',
      phone_number: '',
      note: '',
      latitude: 41.3111,
      longitude: 69.2797,
    },
  });

  const lat = form.watch('latitude');
  const lng = form.watch('longitude');
  const normalizedDigits = cardNumber.replace(/[\s-]+/g, '');
  const isVisa = normalizedDigits.startsWith(payInfo?.rules.visa_prefix || '4');

  useEffect(() => {
    if (!existingOrderId || !isAuthenticated) return;
    let active = true;
    (async () => {
      try {
        const order = await apiRequest<Order>(`/api/delivery/orders/${existingOrderId}/`);
        const info = await apiRequest<PayInfoResponse>(
          `/api/delivery/orders/${existingOrderId}/pay/`,
        );
        if (active) {
          setCreatedOrder(order);
          setPayInfo(info);
        }
      } catch (e) {
        if (active) {
          setError(e instanceof ApiError ? e.message : t('errors.generic'));
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [existingOrderId, isAuthenticated, t]);

  const useBrowserLocation = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        form.setValue('latitude', Number(pos.coords.latitude.toFixed(6)));
        form.setValue('longitude', Number(pos.coords.longitude.toFixed(6)));
      },
      () => {
        setError(t('errors.generic'));
      },
    );
  };

  const handleCreateOrder = async (values: CheckoutForm) => {
    if (!isAuthenticated) {
      navigate('/login', { state: { from: '/checkout' } });
      return;
    }
    if (!restaurantId || items.length === 0) return;

    setError(null);
    try {
      const order = await apiRequest<Order>('/api/delivery/orders/', {
        method: 'POST',
        body: {
          restaurant: restaurantId,
          address: values.address,
          latitude: values.latitude.toFixed(6),
          longitude: values.longitude.toFixed(6),
          phone_number: values.phone_number,
          note: values.note?.trim() || null,
          items: items.map((item) => ({
            product: item.product.id,
            quantity: item.quantity,
          })),
        },
      });
      const info = await apiRequest<PayInfoResponse>(`/api/delivery/orders/${order.id}/pay/`);
      setCreatedOrder(order);
      setPayInfo(info);
      clearCart();
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.message);
        if (e.fieldErrors.address) {
          form.setError('address', { message: e.fieldErrors.address[0] });
        }
      } else {
        setError(t('errors.generic'));
      }
    }
  };

  const handleDemoPay = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createdOrder) return;
    setError(null);
    setPaying(true);
    try {
      const payload: { card_number: string; cvv?: string } = {
        card_number: cardNumber,
      };
      if (isVisa) {
        payload.cvv = cvv;
      }
      const res = await apiRequest<PayConfirmResponse>(
        `/api/delivery/orders/${createdOrder.id}/pay/`,
        {
          method: 'POST',
          body: payload,
        },
      );
      setPaidMessage(res.detail);
      setCreatedOrder(res.order);
      navigate(`/orders/${res.order.id}`, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.generic'));
    } finally {
      setPaying(false);
    }
  };

  if (createdOrder) {
    return (
      <div className="mx-auto max-w-2xl space-y-6">
        <h1 className="text-2xl font-bold">{t('customer.demoPayTitle')}</h1>
        {error && <ErrorState message={error} />}
        {paidMessage && <SuccessBanner message={paidMessage} />}

        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs text-[var(--text-muted)]">#{createdOrder.id}</p>
              <h2 className="text-lg font-bold">{createdOrder.restaurant_name}</h2>
            </div>
            <Badge tone="warning">{t(`status.${createdOrder.status}`)}</Badge>
          </div>

          <div className="space-y-2 border-y border-[var(--border-subtle)] py-3 text-sm">
            <div className="flex justify-between">
              <span className="text-[var(--text-secondary)]">{t('customer.subtotal')}</span>
              <span className="tabular-nums font-semibold">
                {Number(createdOrder.subtotal_price).toLocaleString()} {t('common.sum')}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--text-secondary)]">{t('customer.deliveryFee')}</span>
              <span className="tabular-nums font-semibold">
                {Number(createdOrder.delivery_fee).toLocaleString()} {t('common.sum')}
              </span>
            </div>
            <div className="flex justify-between pt-1 text-base font-extrabold">
              <span>{t('customer.total')}</span>
              <span className="tabular-nums text-[var(--brand-primary)]">
                {Number(createdOrder.total_price).toLocaleString()} {t('common.sum')}
              </span>
            </div>
          </div>

          <form onSubmit={handleDemoPay} className="space-y-4">
            <Input
              label={t('customer.cardNumber')}
              placeholder="8600 1234 5678 9012"
              inputMode="numeric"
              value={cardNumber}
              onChange={(e) => setCardNumber(e.target.value)}
              hint={t('customer.visaCvvNote')}
            />
            {isVisa && (
              <Input
                label={t('customer.cvv')}
                placeholder="123"
                maxLength={4}
                inputMode="numeric"
                value={cvv}
                onChange={(e) => setCvv(e.target.value)}
              />
            )}
            <Button type="submit" loading={paying} className="w-full" size="lg">
              <CreditCard className="h-4 w-4" aria-hidden="true" />
              {t('customer.payNow')} ({Number(createdOrder.total_price).toLocaleString()}{' '}
              {t('common.sum')})
            </Button>
          </form>
        </Card>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 py-8">
        <h1 className="text-2xl font-bold">{t('customer.cartTitle')}</h1>
        <EmptyState title={t('customer.cartEmpty')} />
        <Link to="/" className="inline-block">
          <Button>{t('nav.restaurants')}</Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-4 lg:col-span-5">
        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between gap-2">
            <div>
              <h1 className="text-xl font-bold">{t('customer.cartTitle')}</h1>
              <p className="text-xs font-semibold text-[var(--brand-primary)]">{restaurantName}</p>
            </div>
            <Button size="sm" variant="ghost" onClick={clearCart}>
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
          <p className="mb-4 rounded-xl bg-[var(--bg-subtle)] px-3 py-2 text-xs text-[var(--text-secondary)]">
            {t('customer.singleRestaurantNotice')}
          </p>

          <div className="divide-y divide-[var(--border-subtle)]">
            {items.map((item) => (
              <div key={item.product.id} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold">{item.product.name}</p>
                  <p className="tabular-nums text-xs text-[var(--text-muted)]">
                    {Number(item.product.price).toLocaleString()} {t('common.sum')}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    aria-label="Decrease quantity"
                    onClick={() => updateQuantity(item.product.id, item.quantity - 1)}
                    className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-strong)] cursor-pointer"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="tabular-nums w-6 text-center text-sm font-bold">
                    {item.quantity}
                  </span>
                  <button
                    type="button"
                    aria-label="Increase quantity"
                    onClick={() => updateQuantity(item.product.id, item.quantity + 1)}
                    className="flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-strong)] cursor-pointer"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Remove item"
                    onClick={() => removeItem(item.product.id)}
                    className="ml-1 flex h-8 w-8 items-center justify-center rounded-lg text-[var(--danger)] hover:bg-[var(--danger-soft)] cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="mt-4 border-t border-[var(--border-subtle)] pt-3 text-sm">
            <div className="flex justify-between font-bold">
              <span>{t('customer.subtotal')}</span>
              <span className="tabular-nums">
                {subtotal.toLocaleString()} {t('common.sum')}
              </span>
            </div>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              {t('customer.serverFeeNotice')}
            </p>
          </div>
        </Card>
      </div>

      <div className="space-y-4 lg:col-span-7">
        <Card className="p-5 sm:p-6">
          <h2 className="mb-4 text-xl font-bold">{t('customer.checkoutTitle')}</h2>

          {error && (
            <div className="mb-4">
              <ErrorState message={error} />
            </div>
          )}

          <div className="mb-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-medium text-[var(--text-secondary)]">
                {t('customer.pickLocationHint')}
              </p>
              <Button size="sm" variant="secondary" onClick={useBrowserLocation}>
                <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
                {t('customer.useMyLocation')}
              </Button>
            </div>
            <LeafletMap
              markers={[
                {
                  id: 'dropoff',
                  lat,
                  lng,
                  role: 'customer',
                  popup: t('customer.address'),
                },
              ]}
              onPick={(pickedLat, pickedLng) => {
                form.setValue('latitude', pickedLat);
                form.setValue('longitude', pickedLng);
              }}
            />
            <p className="tabular-nums text-xs text-[var(--text-muted)]">
              GPS: {lat.toFixed(6)}, {lng.toFixed(6)}
            </p>
          </div>

          <form onSubmit={form.handleSubmit(handleCreateOrder)} className="space-y-4">
            <Input
              label={t('customer.address')}
              error={form.formState.errors.address?.message}
              {...form.register('address')}
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label={t('customer.phoneNumber')}
                placeholder="+998901234567"
                error={form.formState.errors.phone_number?.message}
                {...form.register('phone_number')}
              />
              <Input label={t('customer.note')} {...form.register('note')} />
            </div>
            <Button
              type="submit"
              loading={form.formState.isSubmitting}
              className="w-full"
              size="lg"
            >
              {isAuthenticated ? t('customer.createOrderBtn') : t('nav.login')}
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}

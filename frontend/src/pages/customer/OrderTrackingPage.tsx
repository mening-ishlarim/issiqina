import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Bike, Phone, Radio } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest } from '../../api/client';
import { connectAuthorizedSocket } from '../../api/ws';
import type { Order, Restaurant } from '../../api/types';
import { LeafletMap, type MapMarkerItem } from '../../components/maps/LeafletMap';
import { Badge } from '../../components/ui/Badge';
import { getStatusTone } from '../../components/ui/statusTone';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { ErrorState, ListSkeleton } from '../../components/ui/StateViews';

const TIMELINE_STEPS = [
  'awaiting_payment',
  'pending',
  'confirmed',
  'preparing',
  'on_the_way',
  'delivered',
] as const;

export default function OrderTrackingPage() {
  const { id } = useParams();
  const orderId = Number(id);
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();

  const [wsStatus, setWsStatus] = useState<'connecting' | 'open' | 'reconnecting' | 'closed' | 'denied'>('connecting');
  const [liveCourierCoords, setLiveCourierCoords] = useState<{ lat: number; lng: number } | null>(
    null,
  );
  const [actionError, setActionError] = useState<string | null>(null);

  const orderQuery = useQuery({
    queryKey: ['order', i18n.language, orderId],
    queryFn: () => apiRequest<Order>(`/api/delivery/orders/${orderId}/`),
    enabled: Number.isFinite(orderId),
  });

  const restaurantQuery = useQuery({
    queryKey: ['restaurant', i18n.language, orderQuery.data?.restaurant],
    queryFn: () =>
      apiRequest<Restaurant>(`/api/restaurants/${orderQuery.data?.restaurant}/`, {
        auth: false,
      }),
    enabled: Boolean(orderQuery.data?.restaurant),
  });

  useEffect(() => {
    if (!Number.isFinite(orderId)) return;
    const disconnect = connectAuthorizedSocket<{
      latitude?: string;
      longitude?: string;
    }>({
      path: `/ws/orders/${orderId}/`,
      onStatusChange: setWsStatus,
      onMessage: (msg) => {
        if (msg.event === 'courier_location_updated' && msg.data.latitude && msg.data.longitude) {
          setLiveCourierCoords({
            lat: Number(msg.data.latitude),
            lng: Number(msg.data.longitude),
          });
        } else if (msg.event === 'order_status_updated') {
          void queryClient.invalidateQueries({ queryKey: ['order'] });
        }
      },
    });
    return disconnect;
  }, [orderId, queryClient]);

  const cancelMutation = useMutation({
    mutationFn: () =>
      apiRequest<Order>(`/api/delivery/orders/${orderId}/cancel/`, {
        method: 'POST',
      }),
    onSuccess: (updated) => {
      setActionError(null);
      queryClient.setQueryData(['order', i18n.language, orderId], updated);
      void queryClient.invalidateQueries({ queryKey: ['orders'] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiError ? err.message : t('errors.generic'));
    },
  });

  const order = orderQuery.data;
  const restaurant = restaurantQuery.data;

  const markers = useMemo<MapMarkerItem[]>(() => {
    const list: MapMarkerItem[] = [];
    if (order?.latitude && order?.longitude) {
      list.push({
        id: 'customer',
        lat: Number(order.latitude),
        lng: Number(order.longitude),
        role: 'customer',
        popup: order.address,
      });
    }
    if (restaurant?.latitude && restaurant?.longitude) {
      list.push({
        id: 'restaurant',
        lat: Number(restaurant.latitude),
        lng: Number(restaurant.longitude),
        role: 'restaurant',
        popup: restaurant.name || '',
      });
    }
    const courierLat =
      liveCourierCoords?.lat ??
      (order?.assigned_courier?.latitude ? Number(order.assigned_courier.latitude) : null);
    const courierLng =
      liveCourierCoords?.lng ??
      (order?.assigned_courier?.longitude ? Number(order.assigned_courier.longitude) : null);
    if (courierLat !== null && courierLng !== null) {
      list.push({
        id: 'courier',
        lat: courierLat,
        lng: courierLng,
        role: 'courier',
        popup: order?.assigned_courier?.name || t('customer.assignedCourier'),
      });
    }
    return list;
  }, [liveCourierCoords, order, restaurant, t]);

  if (orderQuery.isLoading) {
    return <ListSkeleton rows={4} />;
  }

  if (orderQuery.isError || !order) {
    return (
      <ErrorState
        message={
          orderQuery.error instanceof ApiError ? orderQuery.error.message : t('errors.generic')
        }
      />
    );
  }

  const canCustomerCancel = order.status === 'awaiting_payment' || order.status === 'pending';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/orders"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--text-secondary)] hover:text-[var(--brand-primary)]"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          {t('customer.ordersTitle')}
        </Link>

        <Badge tone={wsStatus === 'open' ? 'success' : wsStatus === 'reconnecting' ? 'warning' : 'neutral'}>
          <Radio className="h-3 w-3" aria-hidden="true" />
          {wsStatus === 'open'
            ? t('customer.wsConnected')
            : wsStatus === 'reconnecting'
              ? t('customer.wsReconnecting')
              : t('customer.wsDisconnected')}
        </Badge>
      </div>

      {actionError && <ErrorState message={actionError} />}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <Card className="p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h1 className="text-xl font-bold">
                  #{order.id} • {order.restaurant_name}
                </h1>
                <p className="text-xs text-[var(--text-secondary)]">{order.address}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge tone={getStatusTone(order.status)}>{t(`status.${order.status}`)}</Badge>
                <Badge tone={getStatusTone(order.payment_status)}>
                  {t(`status.${order.payment_status}`)}
                </Badge>
              </div>
            </div>

            {order.status !== 'cancelled' && (
              <div className="mb-5 grid grid-cols-3 gap-2 sm:grid-cols-6">
                {TIMELINE_STEPS.map((st, idx) => {
                  const currentIdx = TIMELINE_STEPS.indexOf(
                    order.status as (typeof TIMELINE_STEPS)[number],
                  );
                  const reached = currentIdx >= idx;
                  return (
                    <div key={st} className="space-y-1">
                      <div
                        className={`h-1.5 rounded-full ${
                          reached ? 'bg-[var(--brand-primary)]' : 'bg-[var(--bg-subtle)]'
                        }`}
                      />
                      <p className="text-[11px] font-medium leading-tight text-[var(--text-secondary)]">
                        {t(`status.${st}`)}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}

            <LeafletMap markers={markers} heightClass="h-80" />
          </Card>
        </div>

        <div className="space-y-4 lg:col-span-5">
          <Card className="p-5 space-y-4">
            <h2 className="text-lg font-bold">{t('customer.assignedCourier')}</h2>
            {order.assigned_courier ? (
              <div className="rounded-xl bg-[var(--bg-subtle)] p-3.5 text-sm space-y-1">
                <p className="flex items-center gap-2 font-bold">
                  <Bike className="h-4 w-4 text-[var(--brand-primary)]" />
                  {order.assigned_courier.name}
                </p>
                <p className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                  <Phone className="h-3.5 w-3.5" />
                  {order.assigned_courier.phone_number} •{' '}
                  {t(`courier.vehicles.${order.assigned_courier.vehicle_type}`)}
                </p>
                {order.assigned_courier.distance_km && (
                  <p className="tabular-nums text-xs text-[var(--text-muted)]">
                    {order.assigned_courier.distance_km} {t('common.km')}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-sm text-[var(--text-secondary)]">
                {order.payment_status === 'paid'
                  ? t('customer.noCourierYet')
                  : t('status.awaiting_payment')}
              </p>
            )}

            <div className="space-y-2 border-t border-[var(--border-subtle)] pt-3 text-sm">
              {order.items.map((item) => (
                <div key={item.id} className="flex justify-between">
                  <span>
                    {item.product_name} × {item.quantity}
                  </span>
                  <span className="tabular-nums font-medium">
                    {Number(item.subtotal).toLocaleString()} {t('common.sum')}
                  </span>
                </div>
              ))}
              <div className="flex justify-between border-t border-[var(--border-subtle)] pt-2 text-xs text-[var(--text-secondary)]">
                <span>{t('customer.deliveryFee')}</span>
                <span className="tabular-nums">
                  {Number(order.delivery_fee).toLocaleString()} {t('common.sum')}
                </span>
              </div>
              <div className="flex justify-between text-base font-extrabold">
                <span>{t('customer.total')}</span>
                <span className="tabular-nums text-[var(--brand-primary)]">
                  {Number(order.total_price).toLocaleString()} {t('common.sum')}
                </span>
              </div>
            </div>

            <div className="space-y-2 pt-2">
              {order.status === 'awaiting_payment' && order.payment_status === 'unpaid' && (
                <Link to={`/checkout?orderId=${order.id}`} className="block">
                  <Button className="w-full">{t('customer.payNow')}</Button>
                </Link>
              )}

              {canCustomerCancel ? (
                <Button
                  variant="danger"
                  className="w-full"
                  loading={cancelMutation.isPending}
                  onClick={() => cancelMutation.mutate()}
                >
                  {t('customer.cancelOrder')}
                </Button>
              ) : (
                order.status !== 'cancelled' &&
                order.status !== 'delivered' && (
                  <p className="text-xs text-[var(--text-muted)]">
                    {t('customer.cancelBlockedHint')}
                  </p>
                )
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

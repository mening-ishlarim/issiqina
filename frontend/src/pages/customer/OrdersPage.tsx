import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest } from '../../api/client';
import type { Order, OrderStatus, PaginatedResponse } from '../../api/types';
import { Badge } from '../../components/ui/Badge';
import { getStatusTone } from '../../components/ui/statusTone';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Pagination } from '../../components/ui/Pagination';
import { EmptyState, ErrorState, ListSkeleton } from '../../components/ui/StateViews';

const STATUS_FILTERS: (OrderStatus | '')[] = [
  '',
  'awaiting_payment',
  'pending',
  'confirmed',
  'preparing',
  'on_the_way',
  'delivered',
  'cancelled',
];

export default function OrdersPage() {
  const { t, i18n } = useTranslation();
  const [statusFilter, setStatusFilter] = useState<OrderStatus | ''>('');
  const [page, setPage] = useState(1);

  const ordersQuery = useQuery({
    queryKey: ['orders', i18n.language, statusFilter, page],
    queryFn: () =>
      apiRequest<PaginatedResponse<Order>>('/api/delivery/orders/', {
        query: {
          status: statusFilter || undefined,
          page,
        },
      }),
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">{t('customer.ordersTitle')}</h1>

      <div className="flex flex-wrap gap-2">
        {STATUS_FILTERS.map((st) => (
          <button
            key={st || 'all'}
            type="button"
            onClick={() => {
              setStatusFilter(st);
              setPage(1);
            }}
            className={`min-h-[36px] rounded-full px-3.5 text-xs font-semibold cursor-pointer ${
              statusFilter === st
                ? 'bg-[var(--brand-primary)] text-white'
                : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]'
            }`}
          >
            {st ? t(`status.${st}`) : t('common.all')}
          </button>
        ))}
      </div>

      {ordersQuery.isLoading && <ListSkeleton rows={4} />}

      {ordersQuery.isError && (
        <ErrorState
          message={
            ordersQuery.error instanceof ApiError
              ? ordersQuery.error.message
              : t('errors.generic')
          }
          onRetry={() => void ordersQuery.refetch()}
        />
      )}

      {ordersQuery.data && ordersQuery.data.results.length === 0 && (
        <EmptyState title={t('customer.noOrders')} />
      )}

      {ordersQuery.data && ordersQuery.data.results.length > 0 && (
        <>
          <div className="space-y-3">
            {ordersQuery.data.results.map((order) => (
              <Card key={order.id} className="p-4 sm:p-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="tabular-nums text-xs font-bold text-[var(--text-muted)]">
                        #{order.id}
                      </span>
                      <h2 className="text-base font-bold">{order.restaurant_name}</h2>
                      <Badge tone={getStatusTone(order.status)}>
                        {t(`status.${order.status}`)}
                      </Badge>
                      <Badge tone={getStatusTone(order.payment_status)}>
                        {t(`status.${order.payment_status}`)}
                      </Badge>
                    </div>
                    <p className="text-xs text-[var(--text-secondary)]">{order.address}</p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span className="tabular-nums mr-2 text-base font-extrabold">
                      {Number(order.total_price).toLocaleString()} {t('common.sum')}
                    </span>
                    {order.payment_status === 'unpaid' &&
                      order.status === 'awaiting_payment' && (
                        <Link to={`/checkout?orderId=${order.id}`}>
                          <Button size="sm">{t('customer.payNow')}</Button>
                        </Link>
                      )}
                    <Link to={`/orders/${order.id}`}>
                      <Button size="sm" variant="secondary">
                        {t('customer.trackOrder')}
                      </Button>
                    </Link>
                  </div>
                </div>
              </Card>
            ))}
          </div>

          <Pagination
            page={page}
            count={ordersQuery.data.count}
            hasNext={Boolean(ordersQuery.data.next)}
            hasPrevious={Boolean(ordersQuery.data.previous)}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
}

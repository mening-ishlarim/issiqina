import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, MapPin, Plus, Search, ShoppingBag, Utensils } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest, buildMediaUrl } from '../../api/client';
import type { PaginatedResponse, Product, ProductCategory, Restaurant } from '../../api/types';
import { useCart } from '../../context/useCart';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Pagination } from '../../components/ui/Pagination';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export default function RestaurantMenuPage() {
  const { id } = useParams();
  const restaurantId = Number(id);
  const { t, i18n } = useTranslation();
  const { addItem, items, subtotal, totalCount, restaurantId: cartRestId } = useCart();

  const [categoryId, setCategoryId] = useState<number | ''>('');
  const [search, setSearch] = useState('');
  const [minPrice, setMinPrice] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [onlyAvailable, setOnlyAvailable] = useState(false);
  const [page, setPage] = useState(1);

  const restaurantQuery = useQuery({
    queryKey: ['restaurant', i18n.language, restaurantId],
    queryFn: () => apiRequest<Restaurant>(`/api/restaurants/${restaurantId}/`, { auth: false }),
    enabled: Number.isFinite(restaurantId),
  });

  const categoriesQuery = useQuery({
    queryKey: ['product-categories', i18n.language, restaurantId],
    queryFn: () =>
      apiRequest<PaginatedResponse<ProductCategory>>('/api/products/categories/', {
        auth: false,
        query: { restaurant: restaurantId },
      }),
    enabled: Number.isFinite(restaurantId),
  });

  const productsQuery = useQuery({
    queryKey: [
      'products',
      i18n.language,
      restaurantId,
      categoryId,
      search,
      minPrice,
      maxPrice,
      onlyAvailable,
      page,
    ],
    queryFn: () =>
      apiRequest<PaginatedResponse<Product>>('/api/products/', {
        auth: false,
        query: {
          restaurant: restaurantId,
          category: categoryId || undefined,
          search: search.trim() || undefined,
          price__gte: minPrice.trim() || undefined,
          price__lte: maxPrice.trim() || undefined,
          is_available: onlyAvailable ? 'true' : undefined,
          page,
        },
      }),
    enabled: Number.isFinite(restaurantId),
  });

  const restaurant = restaurantQuery.data;

  const getProductQty = (prodId: number) =>
    cartRestId === restaurantId
      ? items.find((i) => i.product.id === prodId)?.quantity || 0
      : 0;

  return (
    <div className="space-y-6 pb-20">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--text-secondary)] hover:text-[var(--brand-primary)]"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        {t('nav.restaurants')}
      </Link>

      {restaurantQuery.isError && (
        <ErrorState
          message={
            restaurantQuery.error instanceof ApiError
              ? restaurantQuery.error.message
              : t('errors.generic')
          }
        />
      )}

      {restaurant && (
        <Card className="overflow-hidden p-5 sm:p-7">
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
            <div className="h-24 w-24 shrink-0 overflow-hidden rounded-2xl bg-[var(--bg-subtle)]">
              {buildMediaUrl(restaurant.logo) ? (
                <img
                  src={buildMediaUrl(restaurant.logo) || ''}
                  alt={restaurant.name || ''}
                  className="h-full w-full object-cover"
                />
              ) : (
                <div className="flex h-full w-full items-center justify-center text-[var(--brand-primary)]">
                  <Utensils className="h-8 w-8" />
                </div>
              )}
            </div>
            <div className="flex-1 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-2xl font-extrabold text-[var(--text-primary)] sm:text-3xl">
                  {restaurant.name}
                </h1>
                <Badge tone={restaurant.is_currently_open ? 'success' : 'danger'}>
                  {restaurant.is_currently_open ? t('common.open') : t('common.closed')}
                </Badge>
                {restaurant.category_name && <Badge tone="brand">{restaurant.category_name}</Badge>}
              </div>
              {restaurant.description && (
                <p className="text-sm text-[var(--text-secondary)]">{restaurant.description}</p>
              )}
              <p className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-muted)]">
                <MapPin className="h-3.5 w-3.5 text-[var(--brand-primary)]" />
                {restaurant.address} • {restaurant.phone_number}
              </p>
            </div>
          </div>
        </Card>
      )}

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-bold">{t('customer.menuTitle')}</h2>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setCategoryId('');
                setPage(1);
              }}
              className={`min-h-[36px] rounded-full px-3.5 text-xs font-semibold cursor-pointer ${
                categoryId === ''
                  ? 'bg-[var(--brand-primary)] text-white'
                  : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]'
              }`}
            >
              {t('common.all')}
            </button>
            {categoriesQuery.data?.results.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => {
                  setCategoryId(cat.id);
                  setPage(1);
                }}
                className={`min-h-[36px] rounded-full px-3.5 text-xs font-semibold cursor-pointer ${
                  categoryId === cat.id
                    ? 'bg-[var(--brand-primary)] text-white'
                    : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]'
                }`}
              >
                {cat.name}
              </button>
            ))}
          </div>
        </div>

        <Card className="grid gap-3 p-4 sm:grid-cols-4" elevated={false}>
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder={t('common.search')}
              aria-label={t('common.search')}
              className="min-h-[44px] w-full rounded-xl border border-[var(--border-strong)] bg-[var(--bg-elevated)] pl-9 pr-3 text-sm"
            />
          </div>
          <Input
            type="number"
            min="0"
            placeholder={t('customer.minPrice')}
            aria-label={t('customer.minPrice')}
            value={minPrice}
            onChange={(e) => {
              setMinPrice(e.target.value);
              setPage(1);
            }}
          />
          <Input
            type="number"
            min="0"
            placeholder={t('customer.maxPrice')}
            aria-label={t('customer.maxPrice')}
            value={maxPrice}
            onChange={(e) => {
              setMaxPrice(e.target.value);
              setPage(1);
            }}
          />
          <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3.5 py-2 text-xs font-semibold">
            <input
              type="checkbox"
              checked={onlyAvailable}
              onChange={(e) => {
                setOnlyAvailable(e.target.checked);
                setPage(1);
              }}
              className="h-4 w-4 accent-[var(--brand-primary)]"
            />
            {t('customer.onlyAvailable')}
          </label>
        </Card>

        {productsQuery.isLoading && <LoadingSkeleton count={6} />}

        {productsQuery.isError && (
          <ErrorState
            message={
              productsQuery.error instanceof ApiError
                ? productsQuery.error.message
                : t('errors.generic')
            }
            onRetry={() => void productsQuery.refetch()}
          />
        )}

        {productsQuery.data && productsQuery.data.results.length === 0 && <EmptyState />}

        {productsQuery.data && productsQuery.data.results.length > 0 && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {productsQuery.data.results.map((prod) => {
                const imgSrc = buildMediaUrl(prod.image);
                const qty = getProductQty(prod.id);
                const disabled = !prod.is_available || !restaurant?.is_currently_open;

                return (
                  <Card key={prod.id} className="flex flex-col overflow-hidden">
                    <div className="relative h-44 bg-[var(--bg-subtle)]">
                      {imgSrc ? (
                        <img
                          src={imgSrc}
                          alt={prod.name || ''}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center text-[var(--text-muted)]">
                          <Utensils className="h-8 w-8 opacity-60" />
                        </div>
                      )}
                      {!prod.is_available && (
                        <div className="absolute right-3 top-3">
                          <Badge tone="danger">{t('customer.unavailable')}</Badge>
                        </div>
                      )}
                    </div>

                    <div className="flex flex-1 flex-col justify-between p-4">
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="font-bold text-[var(--text-primary)]">{prod.name}</h3>
                          {prod.category_name && <Badge>{prod.category_name}</Badge>}
                        </div>
                        {prod.description && (
                          <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">
                            {prod.description}
                          </p>
                        )}
                      </div>

                      <div className="mt-4 flex flex-wrap items-center justify-between gap-2.5 pt-3">
                        <div className="flex flex-wrap items-baseline gap-x-1.5">
                          <span className="whitespace-nowrap tabular-nums text-base font-extrabold text-[var(--text-primary)]">
                            {Number(prod.price).toLocaleString()} {t('common.sum')}
                          </span>
                          {prod.weight && (
                            <span className="whitespace-nowrap text-xs text-[var(--text-muted)]">
                              • {Number(prod.weight).toLocaleString()} g
                            </span>
                          )}
                        </div>
                        <Button
                          size="sm"
                          className="shrink-0 whitespace-nowrap"
                          disabled={disabled}
                          onClick={() => restaurant && addItem(restaurant, prod, 1)}
                        >
                          <Plus className="h-4 w-4" aria-hidden="true" />
                          {qty > 0 ? `${t('customer.addToCart')} (${qty})` : t('customer.addToCart')}
                        </Button>
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>

            <Pagination
              page={page}
              count={productsQuery.data.count}
              hasNext={Boolean(productsQuery.data.next)}
              hasPrevious={Boolean(productsQuery.data.previous)}
              onPageChange={setPage}
            />
          </>
        )}
      </section>

      {totalCount > 0 && (
        <div className="mx-auto w-full max-w-xl">
          <Link
            to="/checkout"
            className="flex items-center justify-between rounded-2xl bg-[var(--brand-primary)] px-5 py-3.5 text-white shadow-xl transition-transform hover:scale-[1.01]"
          >
            <span className="flex items-center gap-2 text-sm font-bold">
              <ShoppingBag className="h-5 w-5" aria-hidden="true" />
              {totalCount} • {t('nav.cart')}
            </span>
            <span className="tabular-nums text-sm font-extrabold">
              {subtotal.toLocaleString()} {t('common.sum')} →
            </span>
          </Link>
        </div>
      )}
    </div>
  );
}

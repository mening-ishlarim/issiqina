import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Clock, MapPin, Search, Utensils } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest, buildMediaUrl } from '../../api/client';
import type { Category, PaginatedResponse, Restaurant } from '../../api/types';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { Pagination } from '../../components/ui/Pagination';
import { EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui/StateViews';

export default function RestaurantsPage() {
  const { t, i18n } = useTranslation();
  const [search, setSearch] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<number | ''>('');
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [page, setPage] = useState(1);

  const categoriesQuery = useQuery({
    queryKey: ['restaurant-categories', i18n.language],
    queryFn: () => apiRequest<PaginatedResponse<Category>>('/api/restaurants/categories/', { auth: false }),
  });

  const restaurantsQuery = useQuery({
    queryKey: ['restaurants', i18n.language, search, selectedCategory, onlyOpen, page],
    queryFn: () =>
      apiRequest<PaginatedResponse<Restaurant>>('/api/restaurants/', {
        auth: false,
        query: {
          search: search.trim() || undefined,
          category: selectedCategory || undefined,
          is_open: onlyOpen ? 'true' : undefined,
          page,
        },
      }),
  });

  return (
    <div className="space-y-8">
      <section className="relative overflow-hidden rounded-3xl border border-[var(--border-subtle)] bg-gradient-to-br from-[#ea580c] via-[#d9480f] to-[#9a3412] p-6 text-white shadow-lg sm:p-10">
        <div className="relative z-10 max-w-2xl space-y-4">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-semibold backdrop-blur-xs">
            <Utensils className="h-3.5 w-3.5" aria-hidden="true" />
            {t('customer.heroBadge')}
          </span>
          <h1 className="text-3xl font-extrabold leading-tight sm:text-4xl">
            {t('customer.heroTitle')}
          </h1>
          <p className="text-sm text-white/88 sm:text-base">{t('customer.heroDesc')}</p>

          <div className="pt-2">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6c5d53]"
                aria-hidden="true"
              />
              <input
                type="search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder={t('customer.searchPlaceholder')}
                aria-label={t('common.search')}
                className="min-h-[48px] w-full rounded-2xl bg-white pl-10 pr-4 text-sm font-medium text-[#1c140f] placeholder:text-[#8a7b70] shadow-md focus-visible:outline-2 focus-visible:outline-white"
              />
            </div>
          </div>
        </div>
      </section>

      <section className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Categories">
          <button
            type="button"
            onClick={() => {
              setSelectedCategory('');
              setPage(1);
            }}
            className={`min-h-[38px] rounded-full px-4 text-xs font-semibold transition-colors cursor-pointer ${
              selectedCategory === ''
                ? 'bg-[var(--brand-primary)] text-white'
                : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--brand-primary)]'
            }`}
          >
            {t('customer.allCategories')}
          </button>
          {categoriesQuery.data?.results.map((cat) => (
            <button
              key={cat.id}
              type="button"
              onClick={() => {
                setSelectedCategory(cat.id);
                setPage(1);
              }}
              className={`min-h-[38px] rounded-full px-4 text-xs font-semibold transition-colors cursor-pointer ${
                selectedCategory === cat.id
                  ? 'bg-[var(--brand-primary)] text-white'
                  : 'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--brand-primary)]'
              }`}
            >
              {cat.name}
            </button>
          ))}
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 self-start rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs font-semibold text-[var(--text-primary)]">
          <input
            type="checkbox"
            checked={onlyOpen}
            onChange={(e) => {
              setOnlyOpen(e.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 accent-[var(--brand-primary)]"
          />
          {t('customer.onlyOpen')}
        </label>
      </section>

      {restaurantsQuery.isLoading && <LoadingSkeleton count={6} />}

      {restaurantsQuery.isError && (
        <ErrorState
          message={
            restaurantsQuery.error instanceof ApiError
              ? restaurantsQuery.error.message
              : t('errors.generic')
          }
          onRetry={() => void restaurantsQuery.refetch()}
        />
      )}

      {restaurantsQuery.data && restaurantsQuery.data.results.length === 0 && (
        <EmptyState title={t('customer.noRestaurants')} />
      )}

      {restaurantsQuery.data && restaurantsQuery.data.results.length > 0 && (
        <>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {restaurantsQuery.data.results.map((rest) => {
              const logoSrc = buildMediaUrl(rest.logo);
              return (
                <Link
                  key={rest.id}
                  to={`/restaurants/${rest.id}`}
                  className="group block rounded-2xl focus-visible:outline-2 focus-visible:outline-[var(--brand-primary)]"
                >
                  <Card className="flex h-full flex-col overflow-hidden transition-transform duration-200 group-hover:-translate-y-0.5">
                    <div className="relative h-44 w-full bg-[var(--bg-subtle)]">
                      {logoSrc ? (
                        <img
                          src={logoSrc}
                          alt={rest.name || ''}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-[var(--brand-soft)] to-[var(--bg-subtle)] text-[var(--brand-primary)]">
                          <Utensils className="h-10 w-10 opacity-70" aria-hidden="true" />
                        </div>
                      )}
                      <div className="absolute right-3 top-3">
                        <Badge tone={rest.is_currently_open ? 'success' : 'danger'}>
                          {rest.is_currently_open ? t('common.open') : t('common.closed')}
                        </Badge>
                      </div>
                    </div>

                    <div className="flex flex-1 flex-col justify-between p-4">
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <h2 className="text-lg font-bold text-[var(--text-primary)] group-hover:text-[var(--brand-primary)]">
                            {rest.name}
                          </h2>
                          {rest.category_name && <Badge tone="brand">{rest.category_name}</Badge>}
                        </div>
                        {rest.description && (
                          <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">
                            {rest.description}
                          </p>
                        )}
                      </div>

                      <div className="mt-4 space-y-1 border-t border-[var(--border-subtle)] pt-3 text-xs text-[var(--text-secondary)]">
                        <p className="flex items-center gap-1.5 truncate">
                          <MapPin className="h-3.5 w-3.5 shrink-0 text-[var(--brand-primary)]" />
                          <span className="truncate">{rest.address}</span>
                        </p>
                        <p className="flex items-center gap-1.5">
                          <Clock className="h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" />
                          <span>
                            {rest.open_time && rest.close_time
                              ? t('customer.workingHours', {
                                  open: rest.open_time.slice(0, 5),
                                  close: rest.close_time.slice(0, 5),
                                })
                              : t('customer.alwaysOpen')}
                          </span>
                        </p>
                      </div>
                    </div>
                  </Card>
                </Link>
              );
            })}
          </div>

          <Pagination
            page={page}
            count={restaurantsQuery.data.count}
            hasNext={Boolean(restaurantsQuery.data.next)}
            hasPrevious={Boolean(restaurantsQuery.data.previous)}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
}

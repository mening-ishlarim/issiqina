import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Plus, Radio, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../../context/useAuth';
import { ApiError, apiRequest, buildMediaUrl } from '../../api/client';
import { compressImageFile } from '../../utils/image';
import { connectAuthorizedSocket } from '../../api/ws';
import type {
  Order,
  PaginatedResponse,
  Product,
  ProductCategory,
  Restaurant,
} from '../../api/types';
import { Badge } from '../../components/ui/Badge';
import { getStatusTone } from '../../components/ui/statusTone';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Pagination } from '../../components/ui/Pagination';
import { Select } from '../../components/ui/Select';
import { EmptyState, ErrorState, ListSkeleton, SuccessBanner } from '../../components/ui/StateViews';

export default function OwnerRestaurantManagePage() {
  const { id } = useParams();
  const restaurantId = Number(id);
  const { user } = useAuth();
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<'orders' | 'products' | 'categories'>('orders');
  const [ordersPage, setOrdersPage] = useState(1);
  const [productsPage, setProductsPage] = useState(1);
  const [wsStatus, setWsStatus] = useState<'connecting' | 'open' | 'reconnecting' | 'closed' | 'denied'>('connecting');
  const [liveNotice, setLiveNotice] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [prodModalOpen, setProdModalOpen] = useState(false);
  const [editingProd, setEditingProd] = useState<Product | null>(null);
  const [prodForm, setProdForm] = useState({
    name_uz: '',
    name_ru: '',
    name_en: '',
    description_uz: '',
    description_ru: '',
    description_en: '',
    price: '',
    weight: '',
    category: '',
    is_available: true,
  });
  const [prodImage, setProdImage] = useState<File | null>(null);

  const [catNameUz, setCatNameUz] = useState('');
  const [catNameRu, setCatNameRu] = useState('');
  const [catNameEn, setCatNameEn] = useState('');

  const restaurantQuery = useQuery({
    queryKey: ['restaurant', i18n.language, restaurantId],
    queryFn: () => apiRequest<Restaurant>(`/api/restaurants/${restaurantId}/`),
    enabled: Number.isFinite(restaurantId),
  });

  const ordersQuery = useQuery({
    queryKey: ['owner-orders', i18n.language, restaurantId, ordersPage],
    queryFn: () =>
      apiRequest<PaginatedResponse<Order>>(`/api/restaurants/${restaurantId}/orders/`, {
        query: { page: ordersPage },
      }),
    enabled: Number.isFinite(restaurantId),
  });

  const productsQuery = useQuery({
    queryKey: ['owner-products', i18n.language, restaurantId, productsPage],
    queryFn: () =>
      apiRequest<PaginatedResponse<Product>>(`/api/restaurants/${restaurantId}/products/`, {
        query: { page: productsPage },
      }),
    enabled: Number.isFinite(restaurantId),
  });

  const categoriesQuery = useQuery({
    queryKey: ['owner-prod-cats', i18n.language, restaurantId],
    queryFn: () =>
      apiRequest<PaginatedResponse<ProductCategory>>('/api/products/categories/', {
        query: { restaurant: restaurantId },
      }),
    enabled: Number.isFinite(restaurantId),
  });

  useEffect(() => {
    if (!Number.isFinite(restaurantId)) return;
    return connectAuthorizedSocket<{ order_id?: number }>({
      path: `/ws/restaurants/${restaurantId}/orders/`,
      onStatusChange: setWsStatus,
      onMessage: (msg) => {
        if (msg.event === 'order_paid' || msg.event === 'order_cancelled') {
          setLiveNotice(`#${msg.data.order_id} • ${msg.event}`);
          void queryClient.invalidateQueries({ queryKey: ['owner-orders'] });
        }
      },
    });
  }, [queryClient, restaurantId]);

  const orderActionMutation = useMutation({
    mutationFn: ({ orderId, action }: { orderId: number; action: 'confirm' | 'preparing' }) =>
      apiRequest<Order>(`/api/restaurants/${restaurantId}/orders/${orderId}/${action}/`, {
        method: 'POST',
      }),
    onSuccess: () => {
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ['owner-orders'] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const saveProductMutation = useMutation({
    mutationFn: async () => {
      const fd = new FormData();
      fd.append('restaurant', String(restaurantId));
      fd.append('name_uz', prodForm.name_uz);
      if (prodForm.name_ru) fd.append('name_ru', prodForm.name_ru);
      if (prodForm.name_en) fd.append('name_en', prodForm.name_en);
      if (prodForm.description_uz) fd.append('description_uz', prodForm.description_uz);
      if (prodForm.description_ru) fd.append('description_ru', prodForm.description_ru);
      if (prodForm.description_en) fd.append('description_en', prodForm.description_en);
      fd.append('price', prodForm.price);
      if (prodForm.weight) fd.append('weight', prodForm.weight);
      if (prodForm.category) fd.append('category', prodForm.category);
      fd.append('is_available', String(prodForm.is_available));
      if (prodImage) {
        const optimizedImage = await compressImageFile(prodImage, { maxDimension: 1280 });
        fd.append('image', optimizedImage);
      }

      if (editingProd) {
        return apiRequest<Product>(`/api/products/${editingProd.id}/`, {
          method: 'PATCH',
          body: fd,
        });
      }
      return apiRequest<Product>('/api/products/', { method: 'POST', body: fd });
    },
    onSuccess: () => {
      setProdModalOpen(false);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ['owner-products'] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const deleteProductMutation = useMutation({
    mutationFn: (idNum: number) => apiRequest(`/api/products/${idNum}/`, { method: 'DELETE' }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['owner-products'] }),
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const addCategoryMutation = useMutation({
    mutationFn: () =>
      apiRequest<ProductCategory>('/api/products/categories/', {
        method: 'POST',
        body: {
          restaurant: restaurantId,
          name_uz: catNameUz,
          name_ru: catNameRu || undefined,
          name_en: catNameEn || undefined,
        },
      }),
    onSuccess: () => {
      setCatNameUz('');
      setCatNameRu('');
      setCatNameEn('');
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ['owner-prod-cats'] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const deleteCategoryMutation = useMutation({
    mutationFn: (catId: number) =>
      apiRequest(`/api/products/categories/${catId}/`, { method: 'DELETE' }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['owner-prod-cats'] }),
  });

  const openCreateProduct = () => {
    setEditingProd(null);
    setProdForm({
      name_uz: '',
      name_ru: '',
      name_en: '',
      description_uz: '',
      description_ru: '',
      description_en: '',
      price: '',
      weight: '',
      category: '',
      is_available: true,
    });
    setProdImage(null);
    setProdModalOpen(true);
  };

  const openEditProduct = (p: Product) => {
    setEditingProd(p);
    setProdForm({
      name_uz: p.name_uz || p.name || '',
      name_ru: p.name_ru || '',
      name_en: p.name_en || '',
      description_uz: p.description_uz || p.description || '',
      description_ru: p.description_ru || '',
      description_en: p.description_en || '',
      price: p.price,
      weight: p.weight ? String(p.weight) : '',
      category: p.category ? String(p.category) : '',
      is_available: p.is_available ?? true,
    });
    setProdImage(null);
    setProdModalOpen(true);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to="/owner"
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--text-secondary)] hover:text-[var(--brand-primary)]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            {t('owner.title')}
          </Link>
          <h1 className="mt-1 text-2xl font-bold">{restaurantQuery.data?.name || '...'}</h1>
        </div>
        <Badge tone={wsStatus === 'open' ? 'success' : 'neutral'}>
          <Radio className="h-3 w-3" aria-hidden="true" />
          {wsStatus === 'open' ? t('customer.wsConnected') : t('customer.wsReconnecting')}
        </Badge>
      </div>

      {err && <ErrorState message={err} />}
      {restaurantQuery.data && user && restaurantQuery.data.owner !== user.id && (
        <ErrorState message={t('errors.http403')} />
      )}
      {liveNotice && <SuccessBanner message={liveNotice} />}

      <div className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] pb-3">
        {(['orders', 'products', 'categories'] as const).map((tabKey) => (
          <Button
            key={tabKey}
            size="sm"
            variant={tab === tabKey ? 'primary' : 'secondary'}
            onClick={() => setTab(tabKey)}
          >
            {t(`owner.${tabKey}Tab`)}
          </Button>
        ))}
      </div>

      {tab === 'orders' && (
        <div className="space-y-4">
          {ordersQuery.isLoading && <ListSkeleton rows={3} />}
          {ordersQuery.data?.results.length === 0 && <EmptyState />}
          {ordersQuery.data?.results.map((order) => (
            <Card key={order.id} className="p-4 sm:p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold">#{order.id}</span>
                    <Badge tone={getStatusTone(order.status)}>{t(`status.${order.status}`)}</Badge>
                    <Badge tone={getStatusTone(order.payment_status)}>
                      {t(`status.${order.payment_status}`)}
                    </Badge>
                  </div>
                  <p className="text-xs text-[var(--text-secondary)]">
                    {order.phone_number} • {order.address}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">
                    {order.items.map((i) => `${i.product_name} × ${i.quantity}`).join(', ')}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <span className="tabular-nums font-bold">
                    {Number(order.total_price).toLocaleString()} {t('common.sum')}
                  </span>
                  {order.status === 'pending' && order.payment_status === 'paid' && (
                    <Button
                      size="sm"
                      loading={orderActionMutation.isPending}
                      onClick={() =>
                        orderActionMutation.mutate({ orderId: order.id, action: 'confirm' })
                      }
                    >
                      {t('owner.confirmOrder')}
                    </Button>
                  )}
                  {order.status === 'confirmed' && order.payment_status === 'paid' && (
                    <Button
                      size="sm"
                      loading={orderActionMutation.isPending}
                      onClick={() =>
                        orderActionMutation.mutate({ orderId: order.id, action: 'preparing' })
                      }
                    >
                      {t('owner.markPreparing')}
                    </Button>
                  )}
                </div>
              </div>
            </Card>
          ))}
          {ordersQuery.data && (
            <Pagination
              page={ordersPage}
              count={ordersQuery.data.count}
              hasNext={Boolean(ordersQuery.data.next)}
              hasPrevious={Boolean(ordersQuery.data.previous)}
              onPageChange={setOrdersPage}
            />
          )}
        </div>
      )}

      {tab === 'products' && (
        <div className="space-y-4">
          <div className="flex justify-end">
            <Button onClick={openCreateProduct}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              {t('owner.addProduct')}
            </Button>
          </div>
          {productsQuery.isLoading && <ListSkeleton rows={3} />}
          {productsQuery.data?.results.length === 0 && <EmptyState />}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {productsQuery.data?.results.map((prod) => (
              <Card key={prod.id} className="flex flex-col justify-between p-4">
                <div className="flex gap-3">
                  {buildMediaUrl(prod.image) && (
                    <img
                      src={buildMediaUrl(prod.image) || ''}
                      alt={prod.name || ''}
                      className="h-16 w-16 rounded-xl object-cover"
                    />
                  )}
                  <div className="min-w-0 flex-1">
                    <h3 className="truncate font-bold">{prod.name}</h3>
                    <p className="tabular-nums text-sm font-semibold text-[var(--brand-primary)]">
                      {Number(prod.price).toLocaleString()} {t('common.sum')}
                    </p>
                    <Badge tone={prod.is_available ? 'success' : 'danger'}>
                      {prod.is_available ? t('common.open') : t('customer.unavailable')}
                    </Badge>
                  </div>
                </div>
                <div className="mt-4 flex justify-end gap-2">
                  <Button size="sm" variant="secondary" onClick={() => openEditProduct(prod)}>
                    {t('common.edit')}
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => deleteProductMutation.mutate(prod.id)}
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </div>
              </Card>
            ))}
          </div>
          {productsQuery.data && (
            <Pagination
              page={productsPage}
              count={productsQuery.data.count}
              hasNext={Boolean(productsQuery.data.next)}
              hasPrevious={Boolean(productsQuery.data.previous)}
              onPageChange={setProductsPage}
            />
          )}
        </div>
      )}

      {tab === 'categories' && (
        <div className="space-y-4">
          <Card className="p-4">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                addCategoryMutation.mutate();
              }}
              className="grid gap-3 sm:grid-cols-4"
            >
              <Input
                label={t('owner.nameUz')}
                required
                value={catNameUz}
                onChange={(e) => setCatNameUz(e.target.value)}
              />
              <Input
                label={t('owner.nameRu')}
                value={catNameRu}
                onChange={(e) => setCatNameRu(e.target.value)}
              />
              <Input
                label={t('owner.nameEn')}
                value={catNameEn}
                onChange={(e) => setCatNameEn(e.target.value)}
              />
              <div className="flex items-end">
                <Button type="submit" loading={addCategoryMutation.isPending} className="w-full">
                  {t('owner.addCategory')}
                </Button>
              </div>
            </form>
          </Card>

          {categoriesQuery.data?.results.map((cat) => (
            <Card key={cat.id} className="flex items-center justify-between p-4">
              <div>
                <p className="font-bold">{cat.name}</p>
                <p className="text-xs text-[var(--text-muted)]">
                  UZ: {cat.name_uz} | RU: {cat.name_ru} | EN: {cat.name_en}
                </p>
              </div>
              <Button
                size="sm"
                variant="danger"
                onClick={() => deleteCategoryMutation.mutate(cat.id)}
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </Button>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={prodModalOpen}
        onClose={() => setProdModalOpen(false)}
        title={editingProd ? t('common.edit') : t('owner.addProduct')}
        maxWidthClass="max-w-2xl"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveProductMutation.mutate();
          }}
          className="space-y-4"
        >
          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={t('owner.nameUz')}
              required
              value={prodForm.name_uz}
              onChange={(e) => setProdForm({ ...prodForm, name_uz: e.target.value })}
            />
            <Input
              label={t('owner.nameRu')}
              value={prodForm.name_ru}
              onChange={(e) => setProdForm({ ...prodForm, name_ru: e.target.value })}
            />
            <Input
              label={t('owner.nameEn')}
              value={prodForm.name_en}
              onChange={(e) => setProdForm({ ...prodForm, name_en: e.target.value })}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={t('owner.descUz')}
              value={prodForm.description_uz}
              onChange={(e) => setProdForm({ ...prodForm, description_uz: e.target.value })}
            />
            <Input
              label={t('owner.descRu')}
              value={prodForm.description_ru}
              onChange={(e) => setProdForm({ ...prodForm, description_ru: e.target.value })}
            />
            <Input
              label={t('owner.descEn')}
              value={prodForm.description_en}
              onChange={(e) => setProdForm({ ...prodForm, description_en: e.target.value })}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={t('owner.price')}
              type="number"
              required
              value={prodForm.price}
              onChange={(e) => setProdForm({ ...prodForm, price: e.target.value })}
            />
            <Input
              label={t('owner.weight')}
              type="number"
              value={prodForm.weight}
              onChange={(e) => setProdForm({ ...prodForm, weight: e.target.value })}
            />
            <Select
              label={t('owner.categoriesTab')}
              value={prodForm.category}
              onChange={(e) => setProdForm({ ...prodForm, category: e.target.value })}
            >
              <option value="">—</option>
              {categoriesQuery.data?.results.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <label className="mb-1 block text-sm font-medium">{t('owner.image')}</label>
              <input
                type="file"
                accept="image/*"
                onChange={(e) => setProdImage(e.target.files?.[0] || null)}
                className="text-xs text-[var(--text-secondary)]"
              />
            </div>
            <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
              <input
                type="checkbox"
                checked={prodForm.is_available}
                onChange={(e) => setProdForm({ ...prodForm, is_available: e.target.checked })}
                className="h-4 w-4 accent-[var(--brand-primary)]"
              />
              {t('customer.onlyAvailable')}
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setProdModalOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={saveProductMutation.isPending}>
              {t('common.save')}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Settings, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest, buildMediaUrl } from '../../api/client';
import type { Category, PaginatedResponse, Restaurant } from '../../api/types';
import { compressImageFile } from '../../utils/image';
import { LeafletMap } from '../../components/maps/LeafletMap';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Pagination } from '../../components/ui/Pagination';
import { Select } from '../../components/ui/Select';
import { EmptyState, ErrorState, ListSkeleton, SuccessBanner } from '../../components/ui/StateViews';

interface RestaurantFormState {
  name_uz: string;
  name_ru: string;
  name_en: string;
  description_uz: string;
  description_ru: string;
  description_en: string;
  address_uz: string;
  address_ru: string;
  address_en: string;
  phone_number: string;
  category: string;
  is_open: boolean;
  open_time: string;
  close_time: string;
  latitude: number;
  longitude: number;
}

const emptyForm: RestaurantFormState = {
  name_uz: '',
  name_ru: '',
  name_en: '',
  description_uz: '',
  description_ru: '',
  description_en: '',
  address_uz: '',
  address_ru: '',
  address_en: '',
  phone_number: '+998901234567',
  category: '',
  is_open: true,
  open_time: '09:00',
  close_time: '23:00',
  latitude: 41.2995,
  longitude: 69.2401,
};

export default function OwnerDashboardPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Restaurant | null>(null);
  const [form, setForm] = useState<RestaurantFormState>(emptyForm);
  const [logoFile, setLogoFile] = useState<File | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const myRestaurantsQuery = useQuery({
    queryKey: ['my-restaurants', i18n.language, page],
    queryFn: () =>
      apiRequest<PaginatedResponse<Restaurant>>('/api/restaurants/mine/', {
        query: { page },
      }),
  });

  const categoriesQuery = useQuery({
    queryKey: ['restaurant-categories', i18n.language],
    queryFn: () =>
      apiRequest<PaginatedResponse<Category>>('/api/restaurants/categories/', { auth: false }),
  });

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm);
    setLogoFile(null);
    setErr(null);
    setModalOpen(true);
  };

  const openEdit = (rest: Restaurant) => {
    setEditing(rest);
    setForm({
      name_uz: rest.name_uz || rest.name || '',
      name_ru: rest.name_ru || '',
      name_en: rest.name_en || '',
      description_uz: rest.description_uz || rest.description || '',
      description_ru: rest.description_ru || '',
      description_en: rest.description_en || '',
      address_uz: rest.address_uz || rest.address || '',
      address_ru: rest.address_ru || '',
      address_en: rest.address_en || '',
      phone_number: rest.phone_number,
      category: rest.category ? String(rest.category) : '',
      is_open: rest.is_open ?? true,
      open_time: rest.open_time ? rest.open_time.slice(0, 5) : '',
      close_time: rest.close_time ? rest.close_time.slice(0, 5) : '',
      latitude: rest.latitude ? Number(rest.latitude) : 41.2995,
      longitude: rest.longitude ? Number(rest.longitude) : 69.2401,
    });
    setLogoFile(null);
    setErr(null);
    setModalOpen(true);
  };

  const saveMutation = useMutation({
    mutationFn: async () => {
      const fd = new FormData();
      fd.append('name_uz', form.name_uz);
      if (form.name_ru) fd.append('name_ru', form.name_ru);
      if (form.name_en) fd.append('name_en', form.name_en);
      if (form.description_uz) fd.append('description_uz', form.description_uz);
      if (form.description_ru) fd.append('description_ru', form.description_ru);
      if (form.description_en) fd.append('description_en', form.description_en);
      fd.append('address_uz', form.address_uz);
      if (form.address_ru) fd.append('address_ru', form.address_ru);
      if (form.address_en) fd.append('address_en', form.address_en);
      fd.append('phone_number', form.phone_number);
      if (form.category) fd.append('category', form.category);
      fd.append('is_open', String(form.is_open));
      if (form.open_time && form.close_time) {
        fd.append('open_time', `${form.open_time}:00`);
        fd.append('close_time', `${form.close_time}:00`);
      }
      fd.append('latitude', form.latitude.toFixed(6));
      fd.append('longitude', form.longitude.toFixed(6));
      if (logoFile) {
        const optimizedLogo = await compressImageFile(logoFile, { maxDimension: 1024 });
        fd.append('logo', optimizedLogo);
      }

      if (editing) {
        return apiRequest<Restaurant>(`/api/restaurants/${editing.id}/`, {
          method: 'PATCH',
          body: fd,
        });
      }
      return apiRequest<Restaurant>('/api/restaurants/', {
        method: 'POST',
        body: fd,
      });
    },
    onSuccess: () => {
      setModalOpen(false);
      setErr(null);
      setSuccess(t('common.save'));
      void queryClient.invalidateQueries({ queryKey: ['my-restaurants'] });
      void queryClient.invalidateQueries({ queryKey: ['restaurants'] });
    },
    onError: (e) => {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) =>
      apiRequest(`/api/restaurants/${id}/`, {
        method: 'DELETE',
      }),
    onSuccess: () => {
      setErr(null);
      setSuccess(t('common.delete'));
      void queryClient.invalidateQueries({ queryKey: ['my-restaurants'] });
      void queryClient.invalidateQueries({ queryKey: ['restaurants'] });
    },
    onError: (e) => {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold">{t('owner.title')}</h1>
          <p className="text-sm text-[var(--text-secondary)]">{t('owner.subtitle')}</p>
        </div>
        <Button onClick={openCreate}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          {t('owner.createRestaurant')}
        </Button>
      </div>

      {err && <ErrorState message={err} />}
      {success && <SuccessBanner message={success} />}

      {myRestaurantsQuery.isLoading && <ListSkeleton rows={3} />}

      {myRestaurantsQuery.data && myRestaurantsQuery.data.results.length === 0 && (
        <EmptyState title={t('owner.noRestaurants')} />
      )}

      {myRestaurantsQuery.data && myRestaurantsQuery.data.results.length > 0 && (
        <>
          <div className="grid gap-4 md:grid-cols-2">
            {myRestaurantsQuery.data.results.map((rest) => {
              const logo = buildMediaUrl(rest.logo);
              return (
                <Card key={rest.id} className="flex flex-col justify-between p-5">
                  <div className="flex items-start gap-4">
                    {logo ? (
                      <img
                        src={logo}
                        alt={rest.name || ''}
                        className="h-16 w-16 rounded-xl object-cover"
                      />
                    ) : (
                      <div className="flex h-16 w-16 items-center justify-center rounded-xl bg-[var(--brand-soft)] font-bold text-[var(--brand-primary)]">
                        {rest.name?.slice(0, 2).toUpperCase()}
                      </div>
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="truncate text-lg font-bold">{rest.name}</h2>
                        <Badge tone={rest.is_currently_open ? 'success' : 'danger'}>
                          {rest.is_currently_open ? t('common.open') : t('common.closed')}
                        </Badge>
                      </div>
                      <p className="mt-1 text-xs text-[var(--text-secondary)]">{rest.address}</p>
                      <p className="text-xs text-[var(--text-muted)]">{rest.phone_number}</p>
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-end gap-2 border-t border-[var(--border-subtle)] pt-3">
                    <Button size="sm" variant="secondary" onClick={() => openEdit(rest)}>
                      <Settings className="h-4 w-4" aria-hidden="true" />
                      {t('common.edit')}
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      loading={deleteMutation.isPending}
                      onClick={() => deleteMutation.mutate(rest.id)}
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </Button>
                    <Link
                      to={`/owner/restaurants/${rest.id}`}
                      className="inline-flex min-h-[38px] items-center justify-center rounded-lg bg-[var(--brand-primary)] px-3 text-sm font-semibold text-white shadow-sm hover:bg-[var(--brand-primary-hover)]"
                    >
                      {t('owner.manageBtn')}
                    </Link>
                  </div>
                </Card>
              );
            })}
          </div>

          <Pagination
            page={page}
            count={myRestaurantsQuery.data.count}
            hasNext={Boolean(myRestaurantsQuery.data.next)}
            hasPrevious={Boolean(myRestaurantsQuery.data.previous)}
            onPageChange={setPage}
          />
        </>
      )}

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? t('common.edit') : t('owner.createRestaurant')}
        maxWidthClass="max-w-2xl"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveMutation.mutate();
          }}
          className="space-y-4"
        >
          {err && <ErrorState message={err} />}
          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={t('owner.nameUz')}
              required
              value={form.name_uz}
              onChange={(e) => setForm({ ...form, name_uz: e.target.value })}
            />
            <Input
              label={t('owner.nameRu')}
              value={form.name_ru}
              onChange={(e) => setForm({ ...form, name_ru: e.target.value })}
            />
            <Input
              label={t('owner.nameEn')}
              value={form.name_en}
              onChange={(e) => setForm({ ...form, name_en: e.target.value })}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={t('owner.addrUz')}
              required
              value={form.address_uz}
              onChange={(e) => setForm({ ...form, address_uz: e.target.value })}
            />
            <Input
              label={t('owner.addrRu')}
              value={form.address_ru}
              onChange={(e) => setForm({ ...form, address_ru: e.target.value })}
            />
            <Input
              label={t('owner.addrEn')}
              value={form.address_en}
              onChange={(e) => setForm({ ...form, address_en: e.target.value })}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={t('owner.descUz')}
              value={form.description_uz}
              onChange={(e) => setForm({ ...form, description_uz: e.target.value })}
            />
            <Input
              label={t('owner.descRu')}
              value={form.description_ru}
              onChange={(e) => setForm({ ...form, description_ru: e.target.value })}
            />
            <Input
              label={t('owner.descEn')}
              value={form.description_en}
              onChange={(e) => setForm({ ...form, description_en: e.target.value })}
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label={t('customer.phoneNumber')}
              required
              value={form.phone_number}
              onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
            />
            <Select
              label={t('customer.allCategories')}
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            >
              <option value="">—</option>
              {categoriesQuery.data?.results.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <Input
              label={t('owner.openTime')}
              type="time"
              value={form.open_time}
              onChange={(e) => setForm({ ...form, open_time: e.target.value })}
            />
            <Input
              label={t('owner.closeTime')}
              type="time"
              value={form.close_time}
              onChange={(e) => setForm({ ...form, close_time: e.target.value })}
            />
            <div className="flex flex-col justify-end">
              <label className="flex min-h-[44px] cursor-pointer items-center gap-2 rounded-xl border border-[var(--border-strong)] px-3 text-sm font-medium">
                <input
                  type="checkbox"
                  checked={form.is_open}
                  onChange={(e) => setForm({ ...form, is_open: e.target.checked })}
                  className="h-4 w-4 accent-[var(--brand-primary)]"
                />
                {t('owner.isOpen')}
              </label>
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium">{t('owner.logo')}</label>
            <input
              type="file"
              accept="image/*"
              onChange={(e) => setLogoFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-[var(--text-secondary)]"
            />
          </div>

          <div className="space-y-1.5">
            <LeafletMap
              heightClass="h-52"
              markers={[
                {
                  id: 'rest-loc',
                  lat: form.latitude,
                  lng: form.longitude,
                  role: 'restaurant',
                },
              ]}
              onPick={(lat, lng) => setForm({ ...form, latitude: lat, longitude: lng })}
            />
            <p className="tabular-nums text-xs text-[var(--text-muted)]">
              GPS: {form.latitude.toFixed(6)}, {form.longitude.toFixed(6)}
            </p>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={saveMutation.isPending}>
              {t('common.save')}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

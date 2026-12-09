import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Clock, ExternalLink, LocateFixed, Navigation } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest } from '../../api/client';
import type {
  Courier,
  CourierEmptyDeliveryResponse,
  CourierRejectResponse,
  DeliveryAssignment,
  PaginatedResponse,
  VehicleType,
} from '../../api/types';
import { useAuth } from '../../context/useAuth';
import { LeafletMap, type MapMarkerItem } from '../../components/maps/LeafletMap';
import { Badge } from '../../components/ui/Badge';
import { getStatusTone } from '../../components/ui/statusTone';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { Pagination } from '../../components/ui/Pagination';
import { Select } from '../../components/ui/Select';
import { EmptyState, ErrorState, ListSkeleton, SuccessBanner } from '../../components/ui/StateViews';

function isDeliveryAssignment(
  value: DeliveryAssignment | CourierEmptyDeliveryResponse | undefined,
): value is DeliveryAssignment {
  return Boolean(value && 'id' in value && typeof value.id === 'number');
}

export default function CourierDashboardPage() {
  const { t, i18n } = useTranslation();
  const { courier, refreshUser } = useAuth();
  const queryClient = useQueryClient();

  const [phone, setPhone] = useState('+998901234567');
  const [vehicle, setVehicle] = useState<VehicleType>('scooter');
  const [lat, setLat] = useState(41.2995);
  const [lng, setLng] = useState(69.2401);
  const [historyPage, setHistoryPage] = useState(1);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const activeQuery = useQuery({
    queryKey: ['courier-active', i18n.language],
    queryFn: () =>
      apiRequest<DeliveryAssignment | CourierEmptyDeliveryResponse>(
        '/api/couriers/deliveries/active/',
      ),
    enabled: Boolean(courier?.is_approved),
  });

  const historyQuery = useQuery({
    queryKey: ['courier-history', i18n.language, historyPage],
    queryFn: () =>
      apiRequest<PaginatedResponse<DeliveryAssignment>>('/api/couriers/deliveries/', {
        query: { page: historyPage },
      }),
    enabled: Boolean(courier?.is_approved),
  });

  const applyMutation = useMutation({
    mutationFn: () =>
      apiRequest<Courier>('/api/couriers/register/', {
        method: 'POST',
        body: {
          phone_number: phone,
          vehicle_type: vehicle,
          latitude: lat.toFixed(6),
          longitude: lng.toFixed(6),
        },
      }),
    onSuccess: async () => {
      setErr(null);
      setMsg(t('courier.pendingApprovalTitle'));
      await refreshUser();
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const toggleAvailMutation = useMutation({
    mutationFn: (nextAvail: boolean) =>
      apiRequest<Courier>('/api/couriers/me/', {
        method: 'PATCH',
        body: { is_available: nextAvail },
      }),
    onSuccess: async () => {
      setErr(null);
      await refreshUser();
      await queryClient.invalidateQueries({ queryKey: ['courier-active'] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const locationMutation = useMutation({
    mutationFn: (coords: { latitude: number; longitude: number }) =>
      apiRequest<Courier>('/api/couriers/me/location/', {
        method: 'POST',
        body: {
          latitude: coords.latitude.toFixed(6),
          longitude: coords.longitude.toFixed(6),
        },
      }),
    onSuccess: async () => {
      setErr(null);
      setMsg(t('courier.shareLocation'));
      await refreshUser();
      await queryClient.invalidateQueries({ queryKey: ['courier-active'] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const claimMutation = useMutation({
    mutationFn: () =>
      apiRequest<DeliveryAssignment | CourierEmptyDeliveryResponse>(
        '/api/couriers/deliveries/claim-nearest/',
        { method: 'POST' },
      ),
    onSuccess: async (res) => {
      setErr(null);
      if ('delivery' in res && res.delivery === null) {
        setMsg(res.detail);
      }
      await refreshUser();
      await queryClient.invalidateQueries({ queryKey: ['courier-active'] });
      await queryClient.invalidateQueries({ queryKey: ['courier-history'] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const deliveryActionMutation = useMutation({
    mutationFn: ({
      assignmentId,
      action,
    }: {
      assignmentId: number;
      action: 'picked-up' | 'delivered' | 'reject';
    }) =>
      apiRequest<DeliveryAssignment | CourierRejectResponse>(
        `/api/couriers/deliveries/${assignmentId}/${action}/`,
        { method: 'POST' },
      ),
    onSuccess: async () => {
      setErr(null);
      await refreshUser();
      await queryClient.invalidateQueries({ queryKey: ['courier-active'] });
      await queryClient.invalidateQueries({ queryKey: ['courier-history'] });
    },
    onError: (e) => setErr(e instanceof ApiError ? e.message : t('errors.generic')),
  });

  const shareBrowserGps = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      const nextLat = Number(pos.coords.latitude.toFixed(6));
      const nextLng = Number(pos.coords.longitude.toFixed(6));
      setLat(nextLat);
      setLng(nextLng);
      if (courier) {
        locationMutation.mutate({ latitude: nextLat, longitude: nextLng });
      }
    });
  };

  if (!courier) {
    return (
      <div className="mx-auto max-w-2xl space-y-6">
        <Card className="p-6 sm:p-8 space-y-5">
          <div>
            <h1 className="text-2xl font-bold">{t('courier.applyTitle')}</h1>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              {t('courier.applySubtitle')}
            </p>
          </div>
          {err && <ErrorState message={err} />}
          {msg && <SuccessBanner message={msg} />}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              applyMutation.mutate();
            }}
            className="space-y-4"
          >
            <Input
              label={t('customer.phoneNumber')}
              required
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
            <Select
              label={t('courier.vehicleType')}
              value={vehicle}
              onChange={(e) => setVehicle(e.target.value as VehicleType)}
            >
              {(['scooter', 'bicycle', 'car', 'foot'] as const).map((vt) => (
                <option key={vt} value={vt}>
                  {t(`courier.vehicles.${vt}`)}
                </option>
              ))}
            </Select>
            <LeafletMap
              heightClass="h-56"
              markers={[{ id: 'me', lat, lng, role: 'courier' }]}
              onPick={(pLat, pLng) => {
                setLat(pLat);
                setLng(pLng);
              }}
            />
            <Button type="submit" loading={applyMutation.isPending} className="w-full" size="lg">
              {t('courier.applyTitle')}
            </Button>
          </form>
        </Card>
      </div>
    );
  }

  if (!courier.is_approved) {
    return (
      <div className="mx-auto max-w-xl py-8">
        <Card className="p-6 sm:p-8 text-center space-y-3">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-[var(--warning-soft)] text-[var(--warning)]">
            <Clock className="h-7 w-7" aria-hidden="true" />
          </div>
          <h1 className="text-xl font-bold">{t('courier.pendingApprovalTitle')}</h1>
          <p className="text-sm text-[var(--text-secondary)]">{t('courier.pendingApprovalDesc')}</p>
          <Badge tone="warning">{t(`courier.vehicles.${courier.vehicle_type}`)}</Badge>
        </Card>
      </div>
    );
  }

  const activeAssignment = isDeliveryAssignment(activeQuery.data) ? activeQuery.data : null;
  const mapMarkers: MapMarkerItem[] = [
    {
      id: 'courier-self',
      lat: courier.latitude ? Number(courier.latitude) : lat,
      lng: courier.longitude ? Number(courier.longitude) : lng,
      role: 'courier',
      popup: t('courier.title'),
    },
  ];
  if (activeAssignment?.destination?.latitude && activeAssignment.destination.longitude) {
    mapMarkers.push({
      id: 'dest',
      lat: Number(activeAssignment.destination.latitude),
      lng: Number(activeAssignment.destination.longitude),
      role: activeAssignment.destination.phase === 'to_restaurant' ? 'restaurant' : 'customer',
      popup: activeAssignment.destination.name,
    });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{t('courier.title')}</h1>
          <p className="text-xs text-[var(--text-secondary)]">
            {courier.first_name} {courier.last_name} •{' '}
            {t(`courier.vehicles.${courier.vehicle_type}`)}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={courier.is_busy ? 'brand' : courier.is_available ? 'success' : 'neutral'}>
            {courier.is_busy
              ? t('courier.busy')
              : courier.is_available
                ? t('courier.available')
                : t('courier.unavailable')}
          </Badge>
          <Button
            size="sm"
            variant="secondary"
            loading={toggleAvailMutation.isPending}
            onClick={() => toggleAvailMutation.mutate(!courier.is_available)}
          >
            {courier.is_available ? t('courier.unavailable') : t('courier.available')}
          </Button>
        </div>
      </div>

      {err && <ErrorState message={err} />}
      {msg && <SuccessBanner message={msg} />}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-6">
          <Card className="p-5 space-y-4">
            <h2 className="text-lg font-bold">{t('courier.activeDelivery')}</h2>
            {activeQuery.isLoading && <ListSkeleton rows={2} />}

            {!activeQuery.isLoading && !activeAssignment && (
              <div className="space-y-3">
                <EmptyState title={t('courier.noActiveDelivery')} />
                {!courier.is_busy && (
                  <Button
                    className="w-full"
                    loading={claimMutation.isPending}
                    onClick={() => claimMutation.mutate()}
                  >
                    {t('courier.claimNearest')}
                  </Button>
                )}
              </div>
            )}

            {activeAssignment && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold">#{activeAssignment.order}</span>
                  <Badge tone={getStatusTone(activeAssignment.stage)}>
                    {t(`status.${activeAssignment.stage}`, {
                      defaultValue: activeAssignment.stage,
                    })}
                  </Badge>
                  <Badge tone={getStatusTone(activeAssignment.order_status)}>
                    {t(`status.${activeAssignment.order_status}`)}
                  </Badge>
                </div>

                {activeAssignment.destination && (
                  <div className="rounded-xl bg-[var(--bg-subtle)] p-4 text-sm space-y-1.5">
                    <p className="font-bold text-[var(--brand-primary)]">
                      {activeAssignment.destination.label}
                    </p>
                    <p className="font-semibold">{activeAssignment.destination.name}</p>
                    <p className="text-xs text-[var(--text-secondary)]">
                      {activeAssignment.destination.address} •{' '}
                      {activeAssignment.destination.phone_number}
                    </p>
                    <div className="flex flex-wrap gap-2 pt-2">
                      {activeAssignment.destination.yandex_maps_url && (
                        <a
                          href={activeAssignment.destination.yandex_maps_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-lg bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs font-semibold hover:underline"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          {t('courier.openYandex')}
                        </a>
                      )}
                      {activeAssignment.destination.google_maps_url && (
                        <a
                          href={activeAssignment.destination.google_maps_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-lg bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs font-semibold hover:underline"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          {t('courier.openGoogle')}
                        </a>
                      )}
                    </div>
                  </div>
                )}

                {activeAssignment.stage === 'reserved' && (
                  <div className="space-y-2">
                    {activeAssignment.order_status !== 'preparing' && (
                      <p className="text-xs text-[var(--warning)]">
                        {t('courier.waitPreparingHint')}
                      </p>
                    )}
                    <div className="flex flex-wrap gap-2">
                      <Button
                        disabled={activeAssignment.order_status !== 'preparing'}
                        loading={deliveryActionMutation.isPending}
                        onClick={() =>
                          deliveryActionMutation.mutate({
                            assignmentId: activeAssignment.id,
                            action: 'picked-up',
                          })
                        }
                      >
                        {t('courier.pickedUpBtn')}
                      </Button>
                      <Button
                        variant="danger"
                        loading={deliveryActionMutation.isPending}
                        onClick={() =>
                          deliveryActionMutation.mutate({
                            assignmentId: activeAssignment.id,
                            action: 'reject',
                          })
                        }
                      >
                        {t('courier.rejectBtn')}
                      </Button>
                    </div>
                  </div>
                )}

                {activeAssignment.stage === 'picked_up' && (
                  <Button
                    className="w-full"
                    loading={deliveryActionMutation.isPending}
                    onClick={() =>
                      deliveryActionMutation.mutate({
                        assignmentId: activeAssignment.id,
                        action: 'delivered',
                      })
                    }
                  >
                    {t('courier.deliveredBtn')}
                  </Button>
                )}
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-4 lg:col-span-6">
          <Card className="p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-bold">{t('courier.shareLocation')}</h2>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={shareBrowserGps}>
                  <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('courier.useBrowserGps')}
                </Button>
                <Button
                  size="sm"
                  loading={locationMutation.isPending}
                  onClick={() => locationMutation.mutate({ latitude: lat, longitude: lng })}
                >
                  <Navigation className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('common.save')}
                </Button>
              </div>
            </div>
            <LeafletMap
              heightClass="h-64"
              markers={mapMarkers}
              onPick={(pLat, pLng) => {
                setLat(pLat);
                setLng(pLng);
              }}
            />
            <p className="tabular-nums text-xs text-[var(--text-muted)]">
              GPS: {lat.toFixed(6)}, {lng.toFixed(6)}
            </p>
          </Card>
        </div>
      </div>

      <section className="space-y-3">
        <h2 className="text-xl font-bold">{t('courier.historyTitle')}</h2>
        {historyQuery.data?.results.length === 0 && <EmptyState />}
        <div className="space-y-2">
          {historyQuery.data?.results.map((item) => (
            <Card key={item.id} className="flex flex-wrap items-center justify-between gap-2 p-4">
              <div>
                <p className="font-bold">
                  #{item.order} • {item.restaurant_name}
                </p>
                <p className="tabular-nums text-xs text-[var(--text-muted)]">
                  {Number(item.total_price).toLocaleString()} {t('common.sum')}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {item.stage !== item.order_status && (
                  <Badge tone={getStatusTone(item.stage)}>
                    {t(`status.${item.stage}`, { defaultValue: item.stage })}
                  </Badge>
                )}
                <Badge tone={getStatusTone(item.order_status)}>
                  {t(`status.${item.order_status}`)}
                </Badge>
              </div>
            </Card>
          ))}
        </div>
        {historyQuery.data && (
          <Pagination
            page={historyPage}
            count={historyQuery.data.count}
            hasNext={Boolean(historyQuery.data.next)}
            hasPrevious={Boolean(historyQuery.data.previous)}
            onPageChange={setHistoryPage}
          />
        )}
      </section>
    </div>
  );
}

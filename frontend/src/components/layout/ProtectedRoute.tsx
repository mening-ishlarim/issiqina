import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../../context/useAuth';
import { useCart } from '../../context/useCart';
import { Button } from '../ui/Button';
import { Modal } from '../ui/Modal';
import { ErrorState, ListSkeleton } from '../ui/StateViews';
import { Navbar } from './Navbar';

export function ProtectedRoute({
  children,
  guestOnly = false,
  requireOwner = false,
}: {
  children: ReactNode;
  guestOnly?: boolean;
  requireOwner?: boolean;
}) {
  const { isAuthenticated, isLoading, user } = useAuth();
  const { t } = useTranslation();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-8">
        <ListSkeleton rows={3} />
      </div>
    );
  }

  if (guestOnly && isAuthenticated) {
    return <Navigate to="/" replace />;
  }

  if (!guestOnly && !isAuthenticated) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (requireOwner && !user?.is_restaurant_owner) {
    return (
      <div className="mx-auto max-w-xl py-8">
        <ErrorState message={t('owner.permissionDenied')} />
      </div>
    );
  }

  return <>{children}</>;
}

export function AppLayout({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const {
    pendingSwitch,
    restaurantName,
    confirmSwitchRestaurant,
    cancelSwitchRestaurant,
  } = useCart();

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-page)] text-[var(--text-primary)]">
      <Navbar />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        {children}
      </main>
      <footer className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] py-6 text-center text-xs text-[var(--text-muted)]">
        <div className="mx-auto max-w-7xl px-4">
          {t('brand.name')} — {t('brand.tagline')}
        </div>
      </footer>

      <Modal
        open={Boolean(pendingSwitch)}
        onClose={cancelSwitchRestaurant}
        title={t('customer.switchRestaurantTitle')}
      >
        <p className="text-sm text-[var(--text-secondary)]">
          {t('customer.switchRestaurantBody', {
            current: restaurantName,
            next: pendingSwitch?.restaurant.name || '',
          })}
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={cancelSwitchRestaurant}>
            {t('common.cancel')}
          </Button>
          <Button onClick={confirmSwitchRestaurant}>{t('customer.clearAndAdd')}</Button>
        </div>
      </Modal>
    </div>
  );
}

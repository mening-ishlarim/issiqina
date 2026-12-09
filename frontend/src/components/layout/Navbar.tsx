import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  Bike,
  LogOut,
  Menu,
  Moon,
  ShoppingBag,
  Store,
  Sun,
  User as UserIcon,
  X,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../context/useAuth';
import { useCart } from '../../context/useCart';
import { useTheme } from '../../context/useTheme';
import type { SupportedLang } from '../../api/types';
import { Button } from '../ui/Button';

const LANGUAGES: { code: SupportedLang; label: string }[] = [
  { code: 'uz', label: 'UZ' },
  { code: 'ru', label: 'RU' },
  { code: 'en', label: 'EN' },
];

export function Navbar() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { isAuthenticated, user, courier, logout } = useAuth();
  const { totalCount } = useCart();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const currentLang = (i18n.language?.slice(0, 2) || 'uz') as SupportedLang;

  const handleLangChange = async (code: SupportedLang) => {
    await i18n.changeLanguage(code);
    await queryClient.invalidateQueries();
  };

  const handleLogout = async () => {
    await logout();
    setMobileOpen(false);
    navigate('/');
  };

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-semibold transition-colors ${
      isActive
        ? 'bg-[var(--brand-soft)] text-[var(--brand-primary)]'
        : 'text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]'
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/92 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link
          to="/"
          className="flex items-center gap-2.5 rounded-xl focus-visible:outline-2 focus-visible:outline-[var(--brand-primary)]"
        >
          <img
            src="/logo.jpg"
            alt={t('brand.name')}
            className="h-10 w-10 rounded-xl border border-[var(--border-subtle)] object-cover"
          />
          <div>
            <span className="font-display block text-lg font-extrabold leading-none tracking-tight text-[var(--text-primary)]">
              {t('brand.name')}
            </span>
            <span className="hidden text-xs text-[var(--text-muted)] sm:block">
              {t('brand.tagline')}
            </span>
          </div>
        </Link>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Main navigation">
          <NavLink to="/" end className={navLinkClass}>
            {t('nav.restaurants')}
          </NavLink>
          {isAuthenticated && (
            <>
              <NavLink to="/orders" className={navLinkClass}>
                {t('nav.orders')}
              </NavLink>
              {user?.is_restaurant_owner && (
                <NavLink to="/owner" className={navLinkClass}>
                  <Store className="h-4 w-4" aria-hidden="true" />
                  {t('nav.owner')}
                </NavLink>
              )}
              <NavLink to="/courier" className={navLinkClass}>
                <Bike className="h-4 w-4" aria-hidden="true" />
                {courier ? t('nav.courier') : t('nav.courierApply')}
              </NavLink>
            </>
          )}
        </nav>

        <div className="flex items-center gap-2">
          <div
            className="hidden items-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-0.5 sm:flex"
            role="group"
            aria-label="Language"
          >
            {LANGUAGES.map((lang) => (
              <button
                key={lang.code}
                type="button"
                onClick={() => void handleLangChange(lang.code)}
                className={`rounded-lg px-2 py-1 text-xs font-bold transition-colors cursor-pointer ${
                  currentLang === lang.code
                    ? 'bg-[var(--bg-surface)] text-[var(--brand-primary)] shadow-xs'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                {lang.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === 'dark' ? t('nav.lightTheme') : t('nav.darkTheme')}
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>

          <Link
            to="/checkout"
            aria-label={t('nav.cart')}
            className="relative inline-flex h-10 items-center gap-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm font-semibold text-[var(--text-primary)] hover:border-[var(--brand-primary)]"
          >
            <ShoppingBag className="h-4 w-4 text-[var(--brand-primary)]" aria-hidden="true" />
            <span className="hidden sm:inline">{t('nav.cart')}</span>
            {totalCount > 0 && (
              <span className="tabular-nums inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--brand-primary)] px-1.5 text-xs font-bold text-white">
                {totalCount}
              </span>
            )}
          </Link>

          {isAuthenticated ? (
            <div className="hidden items-center gap-2 md:flex">
              <Link
                to="/profile"
                className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 text-sm font-semibold text-[var(--text-primary)] hover:border-[var(--brand-primary)]"
              >
                <UserIcon className="h-4 w-4" aria-hidden="true" />
                <span className="max-w-[110px] truncate">{user?.first_name}</span>
              </Link>
              <Button size="sm" variant="ghost" onClick={() => void handleLogout()}>
                <LogOut className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
          ) : (
            <div className="hidden items-center gap-2 md:flex">
              <Link
                to="/login"
                className="inline-flex min-h-[38px] items-center justify-center rounded-lg px-3 text-sm font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
              >
                {t('nav.login')}
              </Link>
              <Link
                to="/register"
                className="inline-flex min-h-[38px] items-center justify-center rounded-lg bg-[var(--brand-primary)] px-3 text-sm font-semibold text-white shadow-sm hover:bg-[var(--brand-primary-hover)]"
              >
                {t('nav.register')}
              </Link>
            </div>
          )}

          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-label="Toggle menu"
            aria-expanded={mobileOpen}
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-primary)] md:hidden cursor-pointer"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-4 md:hidden">
          <div className="mb-3 flex items-center gap-1" role="group" aria-label="Language mobile">
            {LANGUAGES.map((lang) => (
              <button
                key={lang.code}
                type="button"
                onClick={() => void handleLangChange(lang.code)}
                className={`flex-1 rounded-xl py-2 text-xs font-bold cursor-pointer ${
                  currentLang === lang.code
                    ? 'bg-[var(--brand-primary)] text-white'
                    : 'bg-[var(--bg-subtle)] text-[var(--text-secondary)]'
                }`}
              >
                {lang.label}
              </button>
            ))}
          </div>
          <div className="flex flex-col gap-1">
            <NavLink to="/" end className={navLinkClass} onClick={() => setMobileOpen(false)}>
              {t('nav.restaurants')}
            </NavLink>
            {isAuthenticated ? (
              <>
                <NavLink to="/orders" className={navLinkClass} onClick={() => setMobileOpen(false)}>
                  {t('nav.orders')}
                </NavLink>
                {user?.is_restaurant_owner && (
                  <NavLink to="/owner" className={navLinkClass} onClick={() => setMobileOpen(false)}>
                    {t('nav.owner')}
                  </NavLink>
                )}
                <NavLink to="/courier" className={navLinkClass} onClick={() => setMobileOpen(false)}>
                  {courier ? t('nav.courier') : t('nav.courierApply')}
                </NavLink>
                <NavLink to="/profile" className={navLinkClass} onClick={() => setMobileOpen(false)}>
                  {t('nav.profile')}
                </NavLink>
                <button
                  type="button"
                  onClick={() => void handleLogout()}
                  className="mt-2 flex items-center gap-2 rounded-xl px-3 py-2.5 text-left text-sm font-semibold text-[var(--danger)] hover:bg-[var(--danger-soft)] cursor-pointer"
                >
                  <LogOut className="h-4 w-4" />
                  {t('nav.logout')}
                </button>
              </>
            ) : (
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Link to="/login" onClick={() => setMobileOpen(false)}>
                  <Button variant="secondary" className="w-full">
                    {t('nav.login')}
                  </Button>
                </Link>
                <Link to="/register" onClick={() => setMobileOpen(false)}>
                  <Button className="w-full">{t('nav.register')}</Button>
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
}

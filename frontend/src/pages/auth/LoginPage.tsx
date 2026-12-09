import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest } from '../../api/client';
import type { AuthTokenResponse } from '../../api/types';
import { useAuth } from '../../context/useAuth';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { ErrorState } from '../../components/ui/StateViews';

const loginSchema = z.object({
  email: z.string().email(),
  password: z.string().min(1),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const { t } = useTranslation();
  const { setSession } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from || '/';
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginForm) => {
    setServerError(null);
    try {
      const res = await apiRequest<AuthTokenResponse>('/api/accounts/login/', {
        method: 'POST',
        body: values,
        auth: false,
      });
      await setSession(res.tokens, res.user);
      navigate(from, { replace: true });
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : t('errors.generic'));
    }
  };

  return (
    <div className="mx-auto max-w-md py-6">
      <Card className="p-6 sm:p-8">
        <div className="mb-6 text-center">
          <img
            src="/logo.jpg"
            alt={t('brand.name')}
            className="mx-auto mb-3 h-14 w-14 rounded-2xl border border-[var(--border-subtle)] object-cover"
          />
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">
            {t('auth.loginTitle')}
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {t('auth.loginSubtitle')}
          </p>
        </div>

        {serverError && (
          <div className="mb-4">
            <ErrorState message={serverError} />
          </div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <Input
            label={t('auth.email')}
            type="email"
            autoComplete="email"
            error={errors.email?.message}
            {...register('email')}
          />
          <Input
            label={t('auth.password')}
            type="password"
            autoComplete="current-password"
            error={errors.password?.message}
            {...register('password')}
          />
          <div className="flex justify-end">
            <Link
              to="/password-reset"
              className="text-xs font-semibold text-[var(--brand-primary)] hover:underline"
            >
              {t('auth.forgotPassword')}
            </Link>
          </div>
          <Button type="submit" loading={isSubmitting} className="w-full" size="lg">
            {t('nav.login')}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--text-secondary)]">
          {t('auth.noAccount')}{' '}
          <Link to="/register" className="font-semibold text-[var(--brand-primary)] hover:underline">
            {t('nav.register')}
          </Link>
        </p>
      </Card>
    </div>
  );
}

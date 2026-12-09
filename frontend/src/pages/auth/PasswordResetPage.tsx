import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest } from '../../api/client';
import type { PasswordResetRequestResponse, PasswordResetVerifyResponse } from '../../api/types';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { ErrorState, SuccessBanner } from '../../components/ui/StateViews';

const step1Schema = z.object({ email: z.string().email() });
const step2Schema = z.object({ code: z.string().length(6) });
const step3Schema = z
  .object({
    new_password: z.string().min(8),
    new_password_confirm: z.string().min(8),
  })
  .refine((d) => d.new_password === d.new_password_confirm, {
    path: ['new_password_confirm'],
    message: 'Passwords do not match',
  });
const step4Schema = z.object({ code: z.string().length(6) });

export default function PasswordResetPage() {
  const { t } = useTranslation();
  const [step, setStep] = useState<1 | 2 | 3 | 4 | 'done'>(1);
  const [email, setEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const f1 = useForm<z.infer<typeof step1Schema>>({ resolver: zodResolver(step1Schema) });
  const f2 = useForm<z.infer<typeof step2Schema>>({ resolver: zodResolver(step2Schema) });
  const f3 = useForm<z.infer<typeof step3Schema>>({ resolver: zodResolver(step3Schema) });
  const f4 = useForm<z.infer<typeof step4Schema>>({ resolver: zodResolver(step4Schema) });

  const handleStep1 = async (data: z.infer<typeof step1Schema>) => {
    setError(null);
    try {
      const res = await apiRequest<PasswordResetRequestResponse>(
        '/api/accounts/password-reset/request/',
        { method: 'POST', body: data, auth: false },
      );
      setEmail(res.email);
      setStatusMsg(res.detail);
      setStep(2);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.generic'));
    }
  };

  const handleStep2 = async (data: z.infer<typeof step2Schema>) => {
    setError(null);
    try {
      const res = await apiRequest<PasswordResetVerifyResponse>(
        '/api/accounts/password-reset/verify/',
        { method: 'POST', body: { email, code: data.code }, auth: false },
      );
      setResetToken(res.reset_token);
      setStatusMsg(res.detail);
      setStep(3);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.generic'));
    }
  };

  const handleStep3 = async (data: z.infer<typeof step3Schema>) => {
    setError(null);
    try {
      const res = await apiRequest<{ detail: string; email: string }>(
        '/api/accounts/password-reset/new-password/',
        {
          method: 'POST',
          body: {
            email,
            reset_token: resetToken,
            new_password: data.new_password,
            new_password_confirm: data.new_password_confirm,
          },
          auth: false,
        },
      );
      setStatusMsg(res.detail);
      setStep(4);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.generic'));
    }
  };

  const handleStep4 = async (data: z.infer<typeof step4Schema>) => {
    setError(null);
    try {
      const res = await apiRequest<{ detail: string }>(
        '/api/accounts/password-reset/confirm/',
        { method: 'POST', body: { email, code: data.code }, auth: false },
      );
      setStatusMsg(res.detail);
      setStep('done');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.generic'));
    }
  };

  return (
    <div className="mx-auto max-w-md py-6">
      <Card className="p-6 sm:p-8">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">{t('auth.resetTitle')}</h1>
        {step !== 'done' && (
          <div className="my-4 grid grid-cols-4 gap-1.5" aria-label="Reset steps">
            {[1, 2, 3, 4].map((num) => (
              <div
                key={num}
                className={`h-1.5 rounded-full ${
                  num <= step ? 'bg-[var(--brand-primary)]' : 'bg-[var(--bg-subtle)]'
                }`}
              />
            ))}
          </div>
        )}

        {error && (
          <div className="mb-4">
            <ErrorState message={error} />
          </div>
        )}
        {statusMsg && (
          <div className="mb-4">
            <SuccessBanner message={statusMsg} />
          </div>
        )}

        {step === 1 && (
          <form onSubmit={f1.handleSubmit(handleStep1)} className="space-y-4">
            <p className="text-sm font-semibold text-[var(--text-secondary)]">
              {t('auth.resetStep1')}
            </p>
            <Input
              label={t('auth.email')}
              type="email"
              error={f1.formState.errors.email?.message}
              {...f1.register('email')}
            />
            <Button type="submit" loading={f1.formState.isSubmitting} className="w-full">
              {t('common.next')}
            </Button>
          </form>
        )}

        {step === 2 && (
          <form onSubmit={f2.handleSubmit(handleStep2)} className="space-y-4">
            <p className="text-sm font-semibold text-[var(--text-secondary)]">
              {t('auth.resetStep2')}
            </p>
            <Input
              label={t('auth.code')}
              maxLength={6}
              inputMode="numeric"
              className="tabular-nums text-center tracking-widest"
              error={f2.formState.errors.code?.message}
              {...f2.register('code')}
            />
            <Button type="submit" loading={f2.formState.isSubmitting} className="w-full">
              {t('auth.verifyBtn')}
            </Button>
          </form>
        )}

        {step === 3 && (
          <form onSubmit={f3.handleSubmit(handleStep3)} className="space-y-4">
            <p className="text-sm font-semibold text-[var(--text-secondary)]">
              {t('auth.resetStep3')}
            </p>
            <Input
              label={t('auth.newPassword')}
              type="password"
              error={f3.formState.errors.new_password?.message}
              {...f3.register('new_password')}
            />
            <Input
              label={t('auth.newPasswordConfirm')}
              type="password"
              error={f3.formState.errors.new_password_confirm?.message}
              {...f3.register('new_password_confirm')}
            />
            <Button type="submit" loading={f3.formState.isSubmitting} className="w-full">
              {t('common.next')}
            </Button>
          </form>
        )}

        {step === 4 && (
          <form onSubmit={f4.handleSubmit(handleStep4)} className="space-y-4">
            <p className="text-sm font-semibold text-[var(--text-secondary)]">
              {t('auth.resetStep4')}
            </p>
            <Input
              label={t('auth.code')}
              maxLength={6}
              inputMode="numeric"
              className="tabular-nums text-center tracking-widest"
              error={f4.formState.errors.code?.message}
              {...f4.register('code')}
            />
            <Button type="submit" loading={f4.formState.isSubmitting} className="w-full">
              {t('common.confirm')}
            </Button>
          </form>
        )}

        {step === 'done' && (
          <div className="space-y-4">
            <p className="text-sm text-[var(--text-secondary)]">{t('auth.resetSuccess')}</p>
            <Link to="/login">
              <Button className="w-full">{t('nav.login')}</Button>
            </Link>
          </div>
        )}
      </Card>
    </div>
  );
}

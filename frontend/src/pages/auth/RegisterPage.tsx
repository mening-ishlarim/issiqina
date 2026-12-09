import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest } from '../../api/client';
import type { AuthTokenResponse, RegisterResponse } from '../../api/types';
import { useAuth } from '../../context/useAuth';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { ErrorState, SuccessBanner } from '../../components/ui/StateViews';

const step1Schema = z
  .object({
    email: z.string().email(),
    first_name: z.string().min(1).max(150),
    last_name: z.string().min(1).max(150),
    bio: z.string().optional(),
    bothday: z.string().optional(),
    password: z.string().min(8),
    password_confirm: z.string().min(8),
  })
  .refine((data) => data.password === data.password_confirm, {
    path: ['password_confirm'],
    message: 'Passwords do not match',
  });

const step2Schema = z.object({
  code: z.string().length(6),
});

type Step1Form = z.infer<typeof step1Schema>;
type Step2Form = z.infer<typeof step2Schema>;

export default function RegisterPage() {
  const { t } = useTranslation();
  const { setSession } = useAuth();
  const navigate = useNavigate();

  const [step, setStep] = useState<'form' | 'verify'>('form');
  const [pendingData, setPendingData] = useState<Step1Form | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const form1 = useForm<Step1Form>({
    resolver: zodResolver(step1Schema),
  });

  const form2 = useForm<Step2Form>({
    resolver: zodResolver(step2Schema),
  });

  const submitStep1 = async (values: Step1Form) => {
    setServerError(null);
    setInfoMsg(null);
    try {
      const payload = {
        ...values,
        bio: values.bio?.trim() || null,
        bothday: values.bothday?.trim() || null,
      };
      const res = await apiRequest<RegisterResponse>('/api/accounts/register/', {
        method: 'POST',
        body: payload,
        auth: false,
      });
      setPendingData(values);
      setInfoMsg(res.detail);
      setStep('verify');
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
        for (const [field, msgs] of Object.entries(err.fieldErrors)) {
          if (field in values) {
            form1.setError(field as keyof Step1Form, { message: msgs[0] });
          }
        }
      } else {
        setServerError(t('errors.generic'));
      }
    }
  };

  const submitStep2 = async (values: Step2Form) => {
    if (!pendingData) return;
    setServerError(null);
    try {
      const res = await apiRequest<AuthTokenResponse>('/api/accounts/register/verify/', {
        method: 'POST',
        body: {
          email: pendingData.email,
          code: values.code.trim(),
        },
        auth: false,
      });
      await setSession(res.tokens, res.user);
      navigate('/', { replace: true });
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : t('errors.generic'));
    }
  };

  const resendCode = async () => {
    if (!pendingData) return;
    await submitStep1(pendingData);
  };

  return (
    <div className="mx-auto max-w-lg py-6">
      <Card className="p-6 sm:p-8">
        <div className="mb-6 text-center">
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">
            {step === 'form' ? t('auth.registerTitle') : t('auth.verifyTitle')}
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {step === 'form'
              ? t('auth.registerSubtitle')
              : t('auth.verifySubtitle', { email: pendingData?.email || '' })}
          </p>
        </div>

        {serverError && (
          <div className="mb-4">
            <ErrorState message={serverError} />
          </div>
        )}
        {infoMsg && (
          <div className="mb-4">
            <SuccessBanner message={infoMsg} />
          </div>
        )}

        {step === 'form' ? (
          <form onSubmit={form1.handleSubmit(submitStep1)} className="space-y-4" noValidate>
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label={t('auth.firstName')}
                error={form1.formState.errors.first_name?.message}
                {...form1.register('first_name')}
              />
              <Input
                label={t('auth.lastName')}
                error={form1.formState.errors.last_name?.message}
                {...form1.register('last_name')}
              />
            </div>
            <Input
              label={t('auth.email')}
              type="email"
              error={form1.formState.errors.email?.message}
              {...form1.register('email')}
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label={`${t('auth.birthday')} (${t('common.optional')})`}
                type="date"
                error={form1.formState.errors.bothday?.message}
                {...form1.register('bothday')}
              />
              <Input
                label={`${t('auth.bio')} (${t('common.optional')})`}
                error={form1.formState.errors.bio?.message}
                {...form1.register('bio')}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label={t('auth.password')}
                type="password"
                error={form1.formState.errors.password?.message}
                {...form1.register('password')}
              />
              <Input
                label={t('auth.passwordConfirm')}
                type="password"
                error={form1.formState.errors.password_confirm?.message}
                {...form1.register('password_confirm')}
              />
            </div>
            <Button
              type="submit"
              loading={form1.formState.isSubmitting}
              className="w-full"
              size="lg"
            >
              {t('nav.register')}
            </Button>
          </form>
        ) : (
          <form onSubmit={form2.handleSubmit(submitStep2)} className="space-y-4" noValidate>
            <Input
              label={t('auth.code')}
              maxLength={6}
              inputMode="numeric"
              className="tabular-nums tracking-widest text-center text-lg font-bold"
              error={form2.formState.errors.code?.message}
              {...form2.register('code')}
            />
            <Button
              type="submit"
              loading={form2.formState.isSubmitting}
              className="w-full"
              size="lg"
            >
              {t('auth.verifyBtn')}
            </Button>
            <div className="flex items-center justify-between pt-2 text-sm">
              <button
                type="button"
                onClick={() => setStep('form')}
                className="font-semibold text-[var(--text-secondary)] hover:underline cursor-pointer"
              >
                {t('common.back')}
              </button>
              <button
                type="button"
                onClick={() => void resendCode()}
                className="font-semibold text-[var(--brand-primary)] hover:underline cursor-pointer"
              >
                {t('auth.resendCode')}
              </button>
            </div>
          </form>
        )}

        <p className="mt-6 text-center text-sm text-[var(--text-secondary)]">
          {t('auth.haveAccount')}{' '}
          <Link to="/login" className="font-semibold text-[var(--brand-primary)] hover:underline">
            {t('nav.login')}
          </Link>
        </p>
      </Card>
    </div>
  );
}

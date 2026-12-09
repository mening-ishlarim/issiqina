import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useTranslation } from 'react-i18next';
import { ApiError, apiRequest, getStoredTokens } from '../../api/client';
import type { TokenPair, User } from '../../api/types';
import { useAuth } from '../../context/useAuth';
import { Button } from '../../components/ui/Button';
import { Card } from '../../components/ui/Card';
import { Input } from '../../components/ui/Input';
import { ErrorState, SuccessBanner } from '../../components/ui/StateViews';

const profileSchema = z.object({
  first_name: z.string().min(1).max(150),
  last_name: z.string().min(1).max(150),
  bio: z.string().optional(),
  bothday: z.string().optional(),
});

const passwordSchema = z
  .object({
    old_password: z.string().min(1),
    new_password: z.string().min(8),
    new_password_confirm: z.string().min(8),
  })
  .refine((d) => d.new_password === d.new_password_confirm, {
    path: ['new_password_confirm'],
    message: 'Passwords do not match',
  });

export default function ProfilePage() {
  const { t } = useTranslation();
  const { user, refreshUser, updateTokens, logout } = useAuth();
  const navigate = useNavigate();

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [emailStep, setEmailStep] = useState<1 | 2 | 3>(1);
  const [oldEmailCode, setOldEmailCode] = useState('');
  const [pendingNewEmail, setPendingNewEmail] = useState('');
  const [newEmailCode, setNewEmailCode] = useState('');

  const [deleteStep, setDeleteStep] = useState<1 | 2>(1);
  const [deleteCode, setDeleteCode] = useState('');

  const profileForm = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema),
    values: {
      first_name: user?.first_name || '',
      last_name: user?.last_name || '',
      bio: user?.bio || '',
      bothday: user?.bothday || '',
    },
  });

  const pwdForm = useForm<z.infer<typeof passwordSchema>>({
    resolver: zodResolver(passwordSchema),
  });

  const saveProfile = async (values: z.infer<typeof profileSchema>) => {
    setErr(null);
    setMsg(null);
    try {
      await apiRequest<User>('/api/accounts/me/', {
        method: 'PATCH',
        body: {
          first_name: values.first_name,
          last_name: values.last_name,
          bio: values.bio?.trim() || null,
          bothday: values.bothday?.trim() || null,
        },
      });
      await refreshUser();
      setMsg(t('auth.profileUpdated'));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    }
  };

  const changePassword = async (values: z.infer<typeof passwordSchema>) => {
    setErr(null);
    setMsg(null);
    try {
      const res = await apiRequest<{ detail: string; tokens: TokenPair }>(
        '/api/accounts/change-password/',
        { method: 'POST', body: values },
      );
      updateTokens(res.tokens);
      pwdForm.reset();
      setMsg(t('auth.passwordChanged'));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    }
  };

  const requestEmailChange = async () => {
    setErr(null);
    setMsg(null);
    try {
      const res = await apiRequest<{ detail: string }>('/api/accounts/email-change/request/', {
        method: 'POST',
      });
      setMsg(res.detail);
      setEmailStep(2);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    }
  };

  const submitNewEmail = async () => {
    setErr(null);
    setMsg(null);
    try {
      const res = await apiRequest<{ detail: string; new_email: string }>(
        '/api/accounts/email-change/new-email/',
        {
          method: 'POST',
          body: { code: oldEmailCode.trim(), new_email: pendingNewEmail.trim() },
        },
      );
      setPendingNewEmail(res.new_email);
      setMsg(res.detail);
      setEmailStep(3);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    }
  };

  const confirmNewEmail = async () => {
    setErr(null);
    setMsg(null);
    try {
      await apiRequest('/api/accounts/email-change/confirm/', {
        method: 'POST',
        body: { new_email: pendingNewEmail.trim(), code: newEmailCode.trim() },
      });
      await refreshUser();
      setEmailStep(1);
      setOldEmailCode('');
      setPendingNewEmail('');
      setNewEmailCode('');
      setMsg(t('auth.emailChanged'));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    }
  };

  const requestDelete = async () => {
    setErr(null);
    setMsg(null);
    try {
      const res = await apiRequest<{ detail: string }>('/api/accounts/delete/request/', {
        method: 'POST',
      });
      setMsg(res.detail);
      setDeleteStep(2);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    }
  };

  const confirmDelete = async () => {
    setErr(null);
    try {
      const tokens = getStoredTokens();
      await apiRequest('/api/accounts/delete/confirm/', {
        method: 'POST',
        body: { code: deleteCode.trim(), refresh: tokens?.refresh },
      });
      await logout();
      navigate('/', { replace: true });
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : t('errors.generic'));
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">{t('auth.profileTitle')}</h1>

      {err && <ErrorState message={err} />}
      {msg && <SuccessBanner message={msg} />}

      <Card className="p-6">
        <p className="mb-4 text-sm text-[var(--text-secondary)]">{user?.email}</p>
        <form onSubmit={profileForm.handleSubmit(saveProfile)} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label={t('auth.firstName')}
              error={profileForm.formState.errors.first_name?.message}
              {...profileForm.register('first_name')}
            />
            <Input
              label={t('auth.lastName')}
              error={profileForm.formState.errors.last_name?.message}
              {...profileForm.register('last_name')}
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label={t('auth.birthday')} type="date" {...profileForm.register('bothday')} />
            <Input label={t('auth.bio')} {...profileForm.register('bio')} />
          </div>
          <Button type="submit" loading={profileForm.formState.isSubmitting}>
            {t('common.save')}
          </Button>
        </form>
      </Card>

      <Card className="p-6">
        <h2 className="mb-4 text-lg font-bold">{t('auth.changePasswordTitle')}</h2>
        <form onSubmit={pwdForm.handleSubmit(changePassword)} className="space-y-4">
          <Input
            label={t('auth.oldPassword')}
            type="password"
            error={pwdForm.formState.errors.old_password?.message}
            {...pwdForm.register('old_password')}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label={t('auth.newPassword')}
              type="password"
              error={pwdForm.formState.errors.new_password?.message}
              {...pwdForm.register('new_password')}
            />
            <Input
              label={t('auth.newPasswordConfirm')}
              type="password"
              error={pwdForm.formState.errors.new_password_confirm?.message}
              {...pwdForm.register('new_password_confirm')}
            />
          </div>
          <Button type="submit" loading={pwdForm.formState.isSubmitting}>
            {t('common.save')}
          </Button>
        </form>
      </Card>

      <Card className="p-6">
        <h2 className="mb-4 text-lg font-bold">{t('auth.emailChangeTitle')}</h2>
        {emailStep === 1 && (
          <Button variant="secondary" onClick={() => void requestEmailChange()}>
            {t('auth.emailChangeStep1')}
          </Button>
        )}
        {emailStep === 2 && (
          <div className="space-y-3">
            <Input
              label={t('auth.code')}
              maxLength={6}
              value={oldEmailCode}
              onChange={(e) => setOldEmailCode(e.target.value)}
            />
            <Input
              label={t('auth.newEmail')}
              type="email"
              value={pendingNewEmail}
              onChange={(e) => setPendingNewEmail(e.target.value)}
            />
            <Button onClick={() => void submitNewEmail()}>{t('auth.emailChangeStep2')}</Button>
          </div>
        )}
        {emailStep === 3 && (
          <div className="space-y-3">
            <Input
              label={t('auth.code')}
              maxLength={6}
              value={newEmailCode}
              onChange={(e) => setNewEmailCode(e.target.value)}
            />
            <Button onClick={() => void confirmNewEmail()}>{t('auth.emailChangeStep3')}</Button>
          </div>
        )}
      </Card>

      <Card className="border-[var(--danger)]/40 p-6">
        <h2 className="mb-2 text-lg font-bold text-[var(--danger)]">
          {t('auth.deleteAccountTitle')}
        </h2>
        <p className="mb-4 text-sm text-[var(--text-secondary)]">{t('auth.deleteAccountWarn')}</p>
        {deleteStep === 1 ? (
          <Button variant="danger" onClick={() => void requestDelete()}>
            {t('auth.sendDeleteCode')}
          </Button>
        ) : (
          <div className="space-y-3">
            <Input
              label={t('auth.code')}
              maxLength={6}
              value={deleteCode}
              onChange={(e) => setDeleteCode(e.target.value)}
            />
            <Button variant="danger" onClick={() => void confirmDelete()}>
              {t('auth.confirmDelete')}
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}

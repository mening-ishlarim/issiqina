import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Loader2 } from 'lucide-react';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
type Size = 'sm' | 'md' | 'lg';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  children: ReactNode;
}

const variantClasses: Record<Variant, string> = {
  primary:
    'bg-[var(--brand-primary)] text-white hover:bg-[var(--brand-primary-hover)] shadow-sm',
  secondary:
    'bg-[var(--bg-subtle)] text-[var(--text-primary)] border border-[var(--border-strong)] hover:opacity-90',
  ghost:
    'bg-transparent text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]',
  danger:
    'bg-[var(--danger)] text-white hover:opacity-90 shadow-sm',
};

const sizeClasses: Record<Size, string> = {
  sm: 'min-h-[38px] px-3 text-sm rounded-lg',
  md: 'min-h-[44px] px-4 text-sm rounded-xl',
  lg: 'min-h-[48px] px-6 text-base rounded-xl',
};

export function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled,
  className = '',
  children,
  type = 'button',
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-2 font-semibold transition-all cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--brand-primary)] ${variantClasses[variant]} ${sizeClasses[size]} ${className}`}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
      {children}
    </button>
  );
}

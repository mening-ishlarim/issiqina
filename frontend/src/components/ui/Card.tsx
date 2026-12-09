import type { HTMLAttributes, ReactNode } from 'react';

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  elevated?: boolean;
}

export function Card({ children, elevated = true, className = '', ...props }: CardProps) {
  return (
    <div
      className={`rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] ${
        elevated ? 'shadow-[var(--shadow-card)]' : ''
      } ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

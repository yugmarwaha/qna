import { cn } from '../../lib/utils';

interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: 'default' | 'success' | 'warning' | 'ai' | 'neutral' | 'outline';
}

export function Badge({ className, variant = 'default', ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold',
        variant === 'default' && 'bg-accent-subtle text-accent-text',
        variant === 'success' && 'bg-success-subtle text-success-text',
        variant === 'warning' && 'bg-warning-subtle text-warning-text',
        variant === 'neutral' && 'bg-surface-hover text-fg-secondary',
        variant === 'ai' && 'bg-ai-subtle text-ai-text',
        variant === 'outline' && 'border border-border-strong text-fg-secondary',
        className
      )}
      {...props}
    />
  );
}

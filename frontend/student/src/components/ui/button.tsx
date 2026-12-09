import { cn } from '../../lib/utils';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'default' | 'outline' | 'ghost' | 'destructive';
  size?: 'sm' | 'md' | 'lg';
}

export function Button({ className, variant = 'default', size = 'md', ...props }: ButtonProps) {
  return (
    <button
      className={cn(
        'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-xl font-semibold',
        'transition-all duration-200 ease-out hover:-translate-y-px active:translate-y-px active:scale-[0.98]',
        'focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-surface',
        'disabled:opacity-50 disabled:pointer-events-none disabled:transform-none',
        variant === 'default' && 'bg-accent text-on-accent hover:bg-accent-hover hover:shadow-lift focus-visible:ring-ring',
        variant === 'outline' && 'border-[1.5px] border-border-strong text-fg hover:bg-surface-hover focus-visible:ring-ring',
        variant === 'ghost' && 'text-fg-secondary hover:bg-surface-hover hover:text-fg focus-visible:ring-ring',
        variant === 'destructive' && 'bg-danger text-on-accent hover:bg-danger-hover focus-visible:ring-danger',
        size === 'sm' && 'px-3 py-1.5 text-sm',
        size === 'md' && 'px-4 py-2 text-base',
        size === 'lg' && 'px-6 py-3 text-lg',
        className
      )}
      {...props}
    />
  );
}

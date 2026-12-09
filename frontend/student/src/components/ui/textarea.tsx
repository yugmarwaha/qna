import { cn } from '../../lib/utils';

type TextareaProps = React.TextareaHTMLAttributes<HTMLTextAreaElement>;

export function Textarea({ className, ...props }: TextareaProps) {
  return (
    <textarea
      className={cn(
        'w-full rounded-xl border-[1.5px] border-border-strong bg-surface-field px-3.5 py-2.5',
        'transition-[border-color,box-shadow] duration-200 hover:border-fg-muted',
        'text-fg placeholder-fg-muted',
        'focus:outline-none focus:border-accent focus:ring-4 focus:ring-accent/20',
        className
      )}
      {...props}
    />
  );
}

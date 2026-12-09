import { cn } from '../lib/utils';

/** Shows a short label next to an icon when the pointer or keyboard focus is on it. */
export default function Tip({
  label,
  children,
  side = 'bottom',
  align = 'center',
  className = '',
}: {
  label: string;
  children: React.ReactNode;
  side?: 'top' | 'bottom';
  /** Use 'end' for icons at the right edge of the page, so the label stays on screen. */
  align?: 'center' | 'end';
  /** Classes for the wrapper, for example to position it. */
  className?: string;
}) {
  return (
    <span className={cn('group/tip relative inline-flex', className)}>
      {children}
      <span
        role="tooltip"
        className={`pointer-events-none absolute z-30 w-max max-w-[16rem] rounded-lg bg-fg px-2.5 py-1 text-center text-xs font-semibold text-surface opacity-0 shadow-lift transition-opacity duration-150 group-hover/tip:opacity-100 group-focus-within/tip:opacity-100 ${
          side === 'top' ? 'bottom-full mb-2' : 'top-full mt-2'
        } ${align === 'end' ? 'right-0' : 'left-1/2 -translate-x-1/2'}`}
      >
        {label}
      </span>
    </span>
  );
}

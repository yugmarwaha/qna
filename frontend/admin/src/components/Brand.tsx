import { cn } from '../lib/utils';

/** The QnA mark: a tilted rounded square that straightens on hover (parent needs `group`). */
export default function Brand({ label, className }: { label: string; className?: string }) {
  return (
    <span className={cn('group inline-flex min-w-0 items-center gap-2.5 font-display text-lg font-bold text-fg', className)}>
      <span className="grid h-8 w-8 -rotate-6 place-items-center rounded-xl bg-accent text-on-accent transition-transform duration-300 group-hover:rotate-6 group-hover:scale-110">
        Q
      </span>
      <span className="max-w-[14rem] truncate">{label}</span>
    </span>
  );
}

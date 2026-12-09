interface PageHeaderProps {
  eyebrow?: string;
  title: string;
  subtitle?: string;
  /** Buttons shown on the right. */
  actions?: React.ReactNode;
}

/** Title block at the top of each admin page. */
export default function PageHeader({ eyebrow, title, subtitle, actions }: PageHeaderProps) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div>
        {eyebrow && <p className="mb-1 text-sm font-semibold text-accent-text">{eyebrow}</p>}
        <h2 className="font-display text-3xl font-bold text-fg">{title}</h2>
        {subtitle && <p className="mt-1 max-w-xl text-fg-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

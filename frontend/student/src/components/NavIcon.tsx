import { NavLink } from 'react-router-dom';
import type { LucideIcon } from 'lucide-react';
import Tip from './Tip';

interface NavIconProps {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
}

/** Icon link for the header. The current page also shows its name; the others show it on hover. */
export default function NavIcon({ to, label, icon: Icon, end }: NavIconProps) {
  return (
    <Tip label={label}>
      <NavLink
        to={to}
        end={end}
        aria-label={label}
        className={({ isActive }) =>
          `flex h-10 items-center gap-2 rounded-full px-3 text-sm transition-colors ${
            isActive
              ? 'bg-accent-subtle font-semibold text-accent-text'
              : 'text-fg-secondary hover:bg-surface-hover hover:text-fg'
          }`
        }
      >
        {({ isActive }) => (
          <>
            <Icon size={19} aria-hidden="true" />
            {isActive && <span className="whitespace-nowrap">{label}</span>}
          </>
        )}
      </NavLink>
    </Tip>
  );
}

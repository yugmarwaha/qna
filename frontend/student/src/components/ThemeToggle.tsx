import { useEffect, useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { applyTheme, currentTheme, hasStoredTheme, saveTheme, systemTheme, type Theme } from '../lib/theme';
import { cn } from '../lib/utils';
import Tip from './Tip';

export default function ThemeToggle({ className }: { className?: string }) {
  const [theme, setTheme] = useState<Theme>(currentTheme);

  // While the user has not chosen, follow OS changes.
  useEffect(() => {
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => {
      if (!hasStoredTheme()) {
        setTheme(systemTheme());
        applyTheme(systemTheme());
      }
    };
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, []);

  function toggle() {
    const next: Theme = theme === 'dark' ? 'light' : 'dark';
    setTheme(next);
    saveTheme(next);
  }

  const isDark = theme === 'dark';
  const label = isDark ? 'Switch to light theme' : 'Switch to dark theme';
  return (
    <Tip label={label} align="end" className={className}>
    <button
      type="button"
      role="switch"
      aria-checked={isDark}
      onClick={toggle}
      aria-label={label}
      className={cn(
        'relative inline-flex h-9 w-[68px] shrink-0 items-center rounded-full border-[1.5px] border-border-strong bg-surface-hover',
        'transition-colors duration-200 hover:border-fg-muted'
      )}
    >
      <Sun size={15} className="absolute left-2.5 text-fg-muted" aria-hidden="true" />
      <Moon size={15} className="absolute right-2.5 text-fg-muted" aria-hidden="true" />
      <span
        className={cn(
          'absolute left-0.5 grid h-7 w-7 place-items-center rounded-full bg-accent text-on-accent shadow-card',
          'transition-transform duration-200 ease-out',
          isDark && 'translate-x-[32px]'
        )}
      >
        {isDark ? <Moon size={14} aria-hidden="true" /> : <Sun size={14} aria-hidden="true" />}
      </span>
    </button>
    </Tip>
  );
}

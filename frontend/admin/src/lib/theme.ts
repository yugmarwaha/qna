export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'theme';

// True once the user picks a theme in this page view, even when storage is blocked.
let chosenInPage = false;

function readStored(): Theme | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    return value === 'light' || value === 'dark' ? value : null;
  } catch {
    return null; // storage can be blocked; fall back to the OS preference
  }
}

export function systemTheme(): Theme {
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

/** The saved choice, or the OS preference when the user has not chosen yet. */
export function currentTheme(): Theme {
  return readStored() ?? (chosenInPage ? currentFromDom() : systemTheme());
}

export function hasStoredTheme(): boolean {
  return chosenInPage || readStored() !== null;
}

function currentFromDom(): Theme {
  return document.documentElement.classList.contains('dark') ? 'dark' : 'light';
}

export function applyTheme(theme: Theme): void {
  document.documentElement.classList.toggle('dark', theme === 'dark');
}

export function saveTheme(theme: Theme): void {
  chosenInPage = true;
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // The theme still applies for this page view.
  }
  applyTheme(theme);
}

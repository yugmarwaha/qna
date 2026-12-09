import type { Config } from 'tailwindcss';

// Semantic colors point at the CSS variables defined in src/index.css.
const token = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    // The default palette is removed on purpose: only semantic tokens may be used for color.
    colors: {
      transparent: 'transparent',
      current: 'currentColor',
      surface: { DEFAULT: token('surface'), raised: token('surface-raised'), field: token('surface-field'), hover: token('surface-hover') },
      border: { DEFAULT: token('border'), strong: token('border-strong') },
      fg: { DEFAULT: token('fg'), secondary: token('fg-secondary'), muted: token('fg-muted') },
      accent: { DEFAULT: token('accent'), hover: token('accent-hover'), subtle: token('accent-subtle'), text: token('accent-text') },
      'on-accent': token('on-accent'),
      success: { DEFAULT: token('success'), subtle: token('success-subtle'), text: token('success-text') },
      warning: { DEFAULT: token('warning'), subtle: token('warning-subtle'), text: token('warning-text') },
      danger: { DEFAULT: token('danger'), hover: token('danger-hover'), text: token('danger-text') },
      ai: { DEFAULT: token('ai'), subtle: token('ai-subtle'), text: token('ai-text') },
      art: {
        fg: token('art-fg'),
        ink: token('art-ink'),
        mint: token('art-mint'),
        'mint-ink': token('art-mint-ink'),
        'mint-text': token('art-mint-text'),
        logo: token('art-logo'),
      },
      side: { line: token('side-line') },
      ring: token('ring'),
    },
    extend: {
      boxShadow: { card: 'var(--shadow-card)', lift: 'var(--shadow-lift)' },
      fontFamily: {
        sans: ['"DM Sans"', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto', 'Helvetica', 'Arial', 'sans-serif'],
        display: ['"Bricolage Grotesque"', '"DM Sans"', 'sans-serif'],
        hand: ['Caveat', '"Bradley Hand"', 'cursive'],
      },
    },
  },
  plugins: [],
} satisfies Config;

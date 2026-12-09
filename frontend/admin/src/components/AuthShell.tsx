import ThemeToggle from './ThemeToggle';

interface AuthShellProps {
  title: string;
  subtitle: string;
  /** Headline and text on the art panel. */
  headline: string;
  blurb: string;
  children: React.ReactNode;
}

/** Split-screen layout for the login pages: an animated art panel and the form. */
export default function AuthShell({ title, subtitle, headline, blurb, children }: AuthShellProps) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <aside className="auth-art relative hidden flex-col justify-between overflow-hidden p-14 lg:flex">
        <span className="inline-flex items-center gap-2.5 font-display text-xl font-bold">
          <span className="grid h-9 w-9 -rotate-6 place-items-center rounded-xl bg-art-fg text-art-logo">
            Q
          </span>
          QnA
        </span>
        <div>
          <h1 className="max-w-[14ch] font-display text-5xl font-bold leading-[1.05]">{headline}</h1>
          <p className="mt-4 max-w-[38ch] text-lg opacity-90">{blurb}</p>
        </div>
        <div className="relative h-[270px]" aria-hidden="true">
          <div className="bubble bubble-q">When is the first project due?</div>
          <div className="bubble bubble-a">
            <small>AI assistant · from the syllabus</small>
            Project 1 is due Oct 27 at 11:59 pm.<span className="dots" />
          </div>
          <div className="bubble bubble-ok">✓ Answered in 4 s</div>
        </div>
      </aside>

      <main className="relative grid place-items-center px-6 py-12">
        <ThemeToggle className="absolute right-5 top-5" />
        <div className="stagger w-full max-w-sm space-y-4">
          <div>
            <h2 className="font-display text-3xl font-bold text-fg">{title}</h2>
            <p className="mt-1 text-fg-muted">{subtitle}</p>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}

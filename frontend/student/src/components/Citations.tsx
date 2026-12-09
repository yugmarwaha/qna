import { Badge } from './ui/badge';
import type { Post } from '../lib/types';

/** A citation is a link only for http(s) URLs. Anything else shows as plain text. */
function isHttpUrl(url: string) {
  return /^https?:\/\//i.test(url);
}

export function AiBadge() {
  return <Badge variant="ai">✦ AI-generated</Badge>;
}

export function Sources({ citations }: { citations: Post['citations'] }) {
  if (!citations || citations.length === 0) return null;
  return (
    <div className="mt-3 border-t border-border pt-3">
      <p className="text-sm font-medium text-fg-secondary">Sources</p>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
        {citations.map((c) => (
          <li key={c.url}>
            {isHttpUrl(c.url) ? (
              <a
                href={c.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-ai-text font-semibold underline underline-offset-4 hover:text-fg"
              >
                {c.label}
              </a>
            ) : (
              <span className="text-fg-secondary">{c.label}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

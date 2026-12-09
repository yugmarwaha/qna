import { CheckCircle2, Sparkles } from 'lucide-react';
import type { Post } from '../lib/types';
import { timeAgo } from '../lib/utils';
import { Badge } from './ui/badge';
import { Card } from './ui/card';
import { AiBadge, Sources } from './Citations';

/** Round avatar: a spark for the AI, initials for people. */
export function Avatar({ name, role }: { name: string; role: Post['author_role'] }) {
  if (role === 'AI') {
    return (
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-ai text-surface" aria-hidden="true">
        <Sparkles size={18} />
      </span>
    );
  }
  return (
    <span
      className={`grid h-10 w-10 shrink-0 place-items-center rounded-full text-sm font-bold ${
        role === 'STAFF' ? 'bg-accent text-on-accent' : 'bg-surface-hover text-fg'
      }`}
      aria-hidden="true"
    >
      {name.slice(0, 2).toUpperCase()}
    </span>
  );
}

/** One answer or follow-up in a thread. `actions` is shown on the right (staff buttons). */
export default function PostCard({ post, actions }: { post: Post; actions?: React.ReactNode }) {
  const isAi = post.author_role === 'AI';
  return (
    <Card
      className={
        isAi
          ? 'border-ai/60 bg-gradient-to-b from-ai-subtle to-surface-raised to-[140px]'
          : post.is_accepted
            ? 'border-accent ring-4 ring-accent/15'
            : ''
      }
    >
      <div className="flex items-start gap-4 p-5">
        <Avatar name={post.author.display_name} role={post.author_role} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-semibold text-fg">{post.author.display_name}</span>
            {isAi ? (
              <AiBadge />
            ) : (
              <Badge variant={post.author_role === 'STAFF' ? 'default' : 'neutral'}>
                {post.author_role === 'STAFF' ? 'Course staff' : 'Student'}
              </Badge>
            )}
            <Badge variant="outline">{post.kind === 'ANSWER' ? 'Answer' : 'Follow-up'}</Badge>
            {post.is_accepted && (
              <span className="inline-flex items-center gap-1 font-hand text-xl font-bold text-success-text">
                <CheckCircle2 size={16} className="anim-check" aria-hidden="true" /> Verified by staff
              </span>
            )}
            {actions && <span className="ml-auto">{actions}</span>}
          </div>
          <p className="text-xs text-fg-muted">{timeAgo(post.created_at)}</p>
          <p className="mt-3 whitespace-pre-wrap leading-relaxed text-fg">{post.body}</p>
          {isAi && <Sources citations={post.citations} />}
        </div>
      </div>
    </Card>
  );
}

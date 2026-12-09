import { MessageSquareReply, Send, SquareCheckBig } from 'lucide-react';
import { Button } from './ui/button';
import { Card } from './ui/card';
import { Textarea } from './ui/textarea';

interface ComposerProps {
  kind: 'ANSWER' | 'FOLLOWUP';
  setKind: (kind: 'ANSWER' | 'FOLLOWUP') => void;
  body: string;
  setBody: (body: string) => void;
  onSubmit: (e: React.FormEvent) => void;
  posting: boolean;
  error: string;
}

/** The reply box under a thread: pick answer or follow-up, write, post. */
export default function Composer({ kind, setKind, body, setBody, onSubmit, posting, error }: ComposerProps) {
  const options = [
    { value: 'ANSWER', label: 'Answer', icon: SquareCheckBig },
    { value: 'FOLLOWUP', label: 'Follow-up', icon: MessageSquareReply },
  ] as const;
  return (
    <Card className="p-5">
      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex gap-1 rounded-xl bg-surface-hover p-1" role="group" aria-label="Kind of post">
          {options.map(({ value, label, icon: Icon }) => (
            <button
              type="button"
              key={value}
              aria-pressed={kind === value}
              onClick={() => setKind(value)}
              className={`flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
                kind === value ? 'bg-accent-subtle font-semibold text-accent-text' : 'text-fg-secondary hover:text-fg'
              }`}
            >
              <Icon size={16} aria-hidden="true" /> {label}
            </button>
          ))}
        </div>
        <Textarea
          placeholder={kind === 'ANSWER' ? 'Write an answer…' : 'Add a follow-up…'}
          aria-label={kind === 'ANSWER' ? 'Answer' : 'Follow-up'}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={4}
          required
        />
        {error && <p className="text-danger-text text-sm">{error}</p>}
        <div className="flex justify-end">
          <Button type="submit" disabled={posting}>
            <Send size={16} aria-hidden="true" /> {posting ? 'Posting…' : 'Post'}
          </Button>
        </div>
      </form>
    </Card>
  );
}

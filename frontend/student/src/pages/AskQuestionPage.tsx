import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { BadgeCheck, Check, MessageCircleQuestion, Search, Sparkles, SquarePen } from 'lucide-react';
import { api } from '../lib/api';
import { useCourse } from '../lib/CourseContext';
import type { Category, QuestionDetail, QuestionSummary } from '../lib/types';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Textarea } from '../components/ui/textarea';
import { Card } from '../components/ui/card';

const NEXT_STEPS = [
  { icon: MessageCircleQuestion, text: 'You post' },
  { icon: Sparkles, text: 'AI answers in seconds' },
  { icon: BadgeCheck, text: 'Staff verify' },
];

export default function AskQuestionPage() {
  const { courseId } = useCourse();
  const navigate = useNavigate();
  const prefill = (useLocation().state as { title?: string } | null)?.title ?? '';
  const [categories, setCategories] = useState<Category[]>([]);
  const [title, setTitle] = useState(prefill);
  const [body, setBody] = useState('');
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [similar, setSimilar] = useState<QuestionSummary[]>([]);

  useEffect(() => {
    if (!courseId) return;
    api.get<Category[]>(`/courses/${courseId}/categories`).then(setCategories);
  }, [courseId]);

  // Look for questions that were already asked, so the author can read them first.
  useEffect(() => {
    const text = title.trim();
    if (!courseId || text.length < 4) {
      setSimilar([]);
      return;
    }
    const timer = setTimeout(() => {
      api
        .get<QuestionSummary[]>(`/courses/${courseId}/questions?q=${encodeURIComponent(text)}`)
        .then((rows) => setSimilar(rows.slice(0, 4)))
        .catch(() => setSimilar([]));
    }, 400);
    return () => clearTimeout(timer);
  }, [courseId, title]);

  function toggleCategory(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!courseId) return;
    if (selected.size === 0) {
      setError('Select at least one category.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const question = await api.post<QuestionDetail>(`/courses/${courseId}/questions`, {
        title,
        body,
        category_ids: Array.from(selected),
      });
      navigate(`/questions/${question.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to post question');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mx-auto grid max-w-5xl gap-8 px-6 py-8 lg:grid-cols-[1fr_300px]">
      <div className="min-w-0">
        <h2 className="font-display text-4xl font-bold text-fg">Ask a question</h2>
        <p className="mt-1 text-fg-muted">Be specific. A clear title gets a better answer.</p>

        <Card className="mt-6 p-6">
          <form onSubmit={handleSubmit} className="space-y-5">
            <Input
              placeholder="Question title"
              aria-label="Question title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="font-display text-xl font-semibold"
              required
            />
            <Textarea
              placeholder="Describe your question in detail…"
              aria-label="Question details"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={7}
              required
            />
            {categories.length > 0 ? (
              <div>
                <p className="mb-2 text-sm font-semibold text-fg-secondary">Topic (pick at least one)</p>
                <div className="flex flex-wrap gap-2">
                  {categories.map((c) => (
                    <button
                      type="button"
                      key={c.id}
                      aria-pressed={selected.has(c.id)}
                      onClick={() => toggleCategory(c.id)}
                      className={`inline-flex items-center gap-1.5 rounded-full border-[1.5px] px-3.5 py-1.5 text-sm font-medium transition-colors ${
                        selected.has(c.id)
                          ? 'border-accent bg-accent text-on-accent'
                          : 'border-border-strong text-fg-secondary hover:border-accent'
                      }`}
                    >
                      {selected.has(c.id) && <Check size={14} aria-hidden="true" />}
                      {c.name}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-warning-text text-sm">
                This course has no categories yet — ask course staff to add one before you can post a question.
              </p>
            )}
            {error && <p className="text-danger-text text-sm">{error}</p>}
            <div className="flex items-center gap-3 border-t border-border pt-5">
              <Button type="submit" disabled={saving || categories.length === 0}>
                <SquarePen size={16} aria-hidden="true" /> {saving ? 'Posting…' : 'Post question'}
              </Button>
              <Button type="button" variant="ghost" onClick={() => navigate('/questions')}>
                Cancel
              </Button>
            </div>
          </form>
        </Card>
      </div>

      <aside className="space-y-4 lg:mt-24">
        <Card className="p-5">
          <h3 className="font-display text-lg font-semibold text-fg">What happens next</h3>
          <ol className="mt-3 space-y-3">
            {NEXT_STEPS.map(({ icon: Icon, text }, i) => (
              <li key={text} className="flex items-center gap-3">
                <span className="grid h-9 w-9 place-items-center rounded-full bg-accent-subtle text-accent-text">
                  <Icon size={18} aria-hidden="true" />
                </span>
                <span className="text-sm font-medium text-fg-secondary">
                  <span className="font-hand text-lg text-fg-muted">{i + 1}. </span>
                  {text}
                </span>
              </li>
            ))}
          </ol>
        </Card>

        <Card className="p-5">
          <h3 className="flex items-center gap-2 font-display text-lg font-semibold text-fg">
            <Search size={16} aria-hidden="true" /> Already asked?
          </h3>
          {similar.length === 0 ? (
            <p className="mt-2 font-hand text-xl text-fg-muted">
              {title.trim().length < 4 ? 'Type a title and similar questions show up here.' : 'Nothing similar yet.'}
            </p>
          ) : (
            <ul className="mt-2 divide-y divide-border">
              {similar.map((q) => (
                <li key={q.id}>
                  <Link
                    to={`/questions/${q.id}`}
                    className="flex items-start gap-2 py-2 text-sm font-medium text-fg-secondary transition-colors hover:text-accent-text"
                  >
                    {q.has_accepted_answer ? (
                      <BadgeCheck size={16} className="mt-0.5 shrink-0 text-success-text" aria-label="Has a verified answer" />
                    ) : (
                      <MessageCircleQuestion size={16} className="mt-0.5 shrink-0 text-fg-muted" aria-hidden="true" />
                    )}
                    {q.title}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </aside>
    </div>
  );
}

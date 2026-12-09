import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, BadgeCheck, ChevronDown, X, CheckCircle2, MessageCircleQuestion, Search, Sparkles, SquarePen } from 'lucide-react';
import Tip from '../components/Tip';
import { api } from '../lib/api';
import { useCourse } from '../lib/CourseContext';
import type { Category, Post, QuestionDetail, QuestionSummary } from '../lib/types';
import { QUESTIONS_COPY as COPY } from '../lib/copy';
import { Card } from '../components/ui/card';
import { Input } from '../components/ui/input';
import { Badge } from '../components/ui/badge';

const INTRO_KEY = 'qna-intro-hidden';

function readIntroHidden() {
  try {
    return localStorage.getItem(INTRO_KEY) === '1';
  } catch {
    return false;
  }
}

export default function QuestionsPage() {
  const { courses, courseId } = useCourse();
  const navigate = useNavigate();
  const [draft, setDraft] = useState('');
  const [introHidden, setIntroHidden] = useState(readIntroHidden);
  const [previews, setPreviews] = useState<Record<number, Post | null>>({});
  const [questions, setQuestions] = useState<QuestionSummary[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [categoryId, setCategoryId] = useState<string>('');
  const [status, setStatus] = useState<string>('');
  const [q, setQ] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!courseId) return;
    api.get<Category[]>(`/courses/${courseId}/categories`).then(setCategories);
  }, [courseId]);

  useEffect(() => {
    if (!courseId) return;
    setLoading(true);
    const params = new URLSearchParams();
    if (categoryId) params.set('category_id', categoryId);
    if (status) params.set('status', status);
    if (q) params.set('q', q);
    api
      .get<QuestionSummary[]>(`/courses/${courseId}/questions?${params.toString()}`)
      .then(setQuestions)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load questions'))
      .finally(() => setLoading(false));
  }, [courseId, categoryId, status, q]);

  // Load the best answer for the first questions so each row reads as a question and its answer.
  useEffect(() => {
    if (!courseId) return;
    const missing = questions.slice(0, 12).filter((item) => !(item.id in previews));
    missing.forEach((item) => {
      api
        .get<QuestionDetail>(`/courses/${courseId}/questions/${item.id}`)
        .then((detail) => setPreviews((prev) => ({ ...prev, [item.id]: bestAnswer(detail.posts) })))
        .catch(() => setPreviews((prev) => ({ ...prev, [item.id]: null })));
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId, questions]);

  function setIntro(hidden: boolean) {
    setIntroHidden(hidden);
    try {
      localStorage.setItem(INTRO_KEY, hidden ? '1' : '0');
    } catch {
      /* storage can be blocked; the choice then lasts for this page view only */
    }
  }

  function startAsk(e: React.FormEvent) {
    e.preventDefault();
    navigate('/questions/new', { state: { title: draft.trim() } });
  }

  if (!courseId) {
    return <p className="p-8 text-fg-muted">You aren't enrolled in any course yet.</p>;
  }

  const courseName = courses.find((c) => c.id === courseId)?.name ?? 'your course';
  const answered = questions.filter((item) => item.has_accepted_answer).length;

  return (
    <div className="px-6 py-8 max-w-6xl mx-auto">
      {introHidden ? (
        <section className="auth-art mb-8 flex flex-wrap items-center gap-3 rounded-2xl p-4">
          <form onSubmit={startAsk} className="flex min-w-0 flex-1 flex-wrap gap-3">
            <Input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={COPY.askPlaceholder}
              aria-label="Your question"
              className="hero-input min-w-60 flex-1"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-xl bg-art-mint px-6 py-2.5 font-semibold text-art-mint-ink transition-all duration-200 hover:-translate-y-px active:translate-y-px"
            >
              {COPY.askButton} <ArrowRight size={16} />
            </button>
          </form>
          <Tip label="Show how it works">
            <button
              type="button"
              onClick={() => setIntro(false)}
              aria-label="Show how it works"
              className="grid h-10 w-10 place-items-center rounded-full transition-colors hover:bg-art-fg/15"
            >
              <ChevronDown size={20} aria-hidden="true" />
            </button>
          </Tip>
        </section>
      ) : (
      <section className="auth-art relative mb-8 overflow-hidden rounded-3xl p-8 sm:p-10">
        <div className="absolute right-4 top-4 z-10">
          <Tip label="Hide intro">
            <button
              type="button"
              onClick={() => setIntro(true)}
              aria-label="Hide intro"
              className="grid h-9 w-9 place-items-center rounded-full transition-colors hover:bg-art-fg/15"
            >
              <X size={18} aria-hidden="true" />
            </button>
          </Tip>
        </div>
        <div className="grid items-center gap-8 lg:grid-cols-[1fr_340px]">
          <div>
            <p
              className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-art-fg/15 px-3 py-1 text-sm font-semibold"
            >
              <Sparkles size={14} /> {COPY.eyebrow}
            </p>
            <h2 className="max-w-2xl font-display text-3xl font-bold leading-tight sm:text-4xl">
              {COPY.heading} <span className="text-art-mint-text">{courseName}</span>
            </h2>
            <p className="mt-3 max-w-xl text-lg opacity-90">{COPY.subline}</p>
            <form onSubmit={startAsk} className="mt-6 flex max-w-xl flex-wrap gap-3">
              <Input
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder={COPY.askPlaceholder}
                aria-label="Your question"
                className="hero-input min-w-60 flex-1"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-xl bg-art-mint px-6 py-2.5 font-semibold text-art-mint-ink transition-all duration-200 hover:-translate-y-px active:translate-y-px"
              >
                {COPY.askButton} <ArrowRight size={16} />
              </button>
            </form>
          </div>
          <div className="relative hidden h-[250px] lg:block" aria-hidden="true">
            <div className="bubble bubble-q">Do I need to buy Claude Code?</div>
            <div className="bubble bubble-a">
              <small>AI assistant · from the syllabus</small>
              No. The course gives you a free credit.
            </div>
            <div className="bubble bubble-ok">✓ Verified by staff</div>
          </div>
        </div>
        <ol className="mt-8 grid gap-4 border-t border-art-fg/20 pt-6 sm:grid-cols-3">
          {COPY.steps.map((step, i) => {
            const StepIcon = [MessageCircleQuestion, Sparkles, BadgeCheck][i] ?? Sparkles;
            return (
              <li key={step.title}>
                <Tip label={step.text} side="top">
                  <span className="flex items-center gap-3" tabIndex={0}>
                    <span
                      className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-art-fg/20"
                    >
                      <StepIcon size={22} aria-hidden="true" />
                    </span>
                    <span className="font-semibold">
                      <span className="font-hand text-xl opacity-80">{i + 1}. </span>
                      {step.title}
                    </span>
                  </span>
                </Tip>
              </li>
            );
          })}
        </ol>
      </section>
      )}

      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h3 className="font-display text-2xl font-bold text-fg">Recent questions</h3>
          <p className="text-sm text-fg-muted">
            {questions.length} question{questions.length === 1 ? '' : 's'} · {answered} with a verified answer
          </p>
        </div>
        <Tip label="Ask a question">
          <Link
            to="/questions/new"
            aria-label="Ask a question"
            className="grid h-11 w-11 place-items-center rounded-full bg-accent text-on-accent transition-all duration-200 hover:-translate-y-px hover:bg-accent-hover hover:shadow-lift active:translate-y-px"
          >
            <SquarePen size={20} aria-hidden="true" />
          </Link>
        </Tip>
      </div>

      <div className="grid gap-8 lg:grid-cols-[220px_1fr]">
        <aside className="space-y-6 lg:sticky lg:top-24 lg:self-start">
          <div>
            <h3 className="mb-2 px-1 text-xs font-semibold uppercase tracking-widest text-fg-muted">Topics</h3>
            <div className="flex flex-wrap gap-1 lg:flex-col" role="group" aria-label="Filter by category">
              <button
                type="button"
                aria-pressed={categoryId === ''}
                onClick={() => setCategoryId('')}
                className={topicClass(categoryId === '')}
              >
                All topics
              </button>
              {categories.map((c) => (
                <button
                  type="button"
                  key={c.id}
                  aria-pressed={categoryId === String(c.id)}
                  onClick={() => setCategoryId(String(c.id))}
                  className={topicClass(categoryId === String(c.id))}
                >
                  {c.name}
                </button>
              ))}
            </div>
          </div>
          <div>
            <h3 className="mb-2 px-1 text-xs font-semibold uppercase tracking-widest text-fg-muted">Status</h3>
            <div className="flex gap-1 rounded-xl bg-surface-hover p-1" role="group" aria-label="Filter by status">
              {[
                ['', 'All'],
                ['OPEN', 'Open'],
                ['CLOSED', 'Closed'],
              ].map(([value, label]) => (
                <button
                  type="button"
                  key={value}
                  aria-pressed={status === value}
                  onClick={() => setStatus(value)}
                  className={`flex-1 rounded-lg px-2 py-1.5 text-sm font-medium transition-colors ${
                    status === value ? 'bg-accent-subtle font-semibold text-accent-text' : 'text-fg-secondary hover:text-fg'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </aside>

        <section className="min-w-0">
          <div className="relative mb-4">
            <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-fg-muted" />
            <Input
              placeholder="Search questions…"
              aria-label="Search questions"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="pl-10"
            />
          </div>

          {error && <p className="text-danger-text mb-4 text-sm">{error}</p>}

          {loading ? (
            <div className="space-y-3" aria-label="Loading questions">
              {[0, 1, 2].map((i) => (
                <Card key={i} className="px-6 py-5 space-y-3">
                  <div className="shimmer h-4 w-2/3" />
                  <div className="shimmer h-3 w-1/3" />
                </Card>
              ))}
            </div>
          ) : questions.length === 0 ? (
            <Card className="flex flex-col items-center gap-2 border-dashed px-6 py-12 text-center">
              <MessageCircleQuestion size={36} className="text-accent-text" aria-hidden="true" />
              <p className="font-hand text-3xl font-bold text-fg">Nothing here yet. Be the first to ask!</p>
              <p className="max-w-sm text-fg-muted">
                No question matches these filters. Clear them, or post a new question and the AI assistant will reply.
              </p>
              <Link
                to="/questions/new"
                className="mt-2 inline-flex items-center gap-1.5 rounded-xl bg-accent px-5 py-2.5 font-semibold text-on-accent transition-all duration-200 hover:-translate-y-px hover:bg-accent-hover"
              >
                <SquarePen size={16} /> Ask a question
              </Link>
            </Card>
          ) : (
            <div className="stagger space-y-3">
              {questions.map((question) => (
                <Link key={question.id} to={`/questions/${question.id}`} className="block rounded-2xl">
                  <Card className="px-6 py-5 transition-all duration-200 hover:-translate-y-0.5 hover:border-accent hover:shadow-lift">
                    <div className="flex items-start justify-between gap-4">
                      <h4 className="min-w-0 flex-1 font-display text-xl font-semibold leading-snug text-fg">
                        {question.title}
                      </h4>
                      <Badge variant={question.status === 'OPEN' ? 'success' : 'outline'}>{question.status}</Badge>
                    </div>
                    <p className="mt-1 text-sm text-fg-muted">
                      Asked by {question.author.display_name} · {question.post_count} repl
                      {question.post_count === 1 ? 'y' : 'ies'}
                    </p>
                    <AnswerPreview post={previews[question.id]} loaded={question.id in previews} />
                    <div className="mt-4 flex flex-wrap gap-2">
                      {question.categories.map((c) => (
                        <Badge key={c.id} variant="neutral">
                          {c.name}
                        </Badge>
                      ))}
                    </div>
                  </Card>
                </Link>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function topicClass(active: boolean) {
  return `rounded-xl px-3 py-1.5 text-left text-sm font-medium transition-colors ${
    active ? 'bg-accent-subtle font-semibold text-accent-text' : 'text-fg-secondary hover:bg-surface-hover'
  }`;
}

/** The answer to show under a question: verified first, then AI, then staff, then anything. */
function bestAnswer(posts: Post[]): Post | null {
  const answers = posts.filter((p) => p.kind === 'ANSWER');
  return (
    answers.find((p) => p.is_accepted) ??
    answers.find((p) => p.author_role === 'AI') ??
    answers.find((p) => p.author_role === 'STAFF') ??
    answers[0] ??
    null
  );
}

function AnswerPreview({ post, loaded }: { post: Post | null | undefined; loaded: boolean }) {
  if (!loaded) {
    return <div className="shimmer mt-4 h-14" />;
  }
  if (!post) {
    return (
      <p className="mt-4 rounded-xl border-[1.5px] border-dashed border-border-strong px-4 py-3 font-hand text-xl text-fg-muted">
        No answer yet. Open the question to help out!
      </p>
    );
  }
  const isAi = post.author_role === 'AI';
  const who = isAi ? 'AI assistant' : post.author_role === 'STAFF' ? 'Course staff' : post.author.display_name;
  return (
    <div className={`mt-4 rounded-r-xl border-l-4 py-2 pl-4 pr-3 ${isAi ? 'border-ai bg-ai-subtle/60' : 'border-accent bg-accent-subtle/60'}`}>
      <p className={`mb-1 flex flex-wrap items-center gap-x-2 text-sm font-semibold ${isAi ? 'text-ai-text' : 'text-accent-text'}`}>
        {isAi && <Sparkles size={13} />}
        {who} answered
        {post.is_accepted && (
          <span className="inline-flex items-center gap-1 rounded-full bg-success-subtle px-2 py-0.5 text-xs text-success-text">
            <CheckCircle2 size={13} className="anim-check" /> Verified
          </span>
        )}
        {isAi && post.citations.length > 0 && (
          <span className="text-xs font-medium text-fg-muted">
            {post.citations.length} source{post.citations.length === 1 ? '' : 's'}
          </span>
        )}
      </p>
      <p className="line-clamp-2 text-[15px] leading-relaxed text-fg-secondary">{post.body}</p>
    </div>
  );
}

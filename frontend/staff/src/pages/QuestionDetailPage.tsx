import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Lock, LockOpen, RefreshCw, ShieldCheck } from 'lucide-react';
import Tip from '../components/Tip';
import { api } from '../lib/api';
import { useCourse } from '../lib/CourseContext';
import type { QuestionDetail } from '../lib/types';
import { Card } from '../components/ui/card';
import { Badge } from '../components/ui/badge';
import Composer from '../components/Composer';
import PostCard, { Avatar } from '../components/PostCard';
import { timeAgo } from '../lib/utils';
import { Button } from '../components/ui/button';

export default function QuestionDetailPage() {
  const { courseId } = useCourse();
  const { questionId } = useParams();
  const [question, setQuestion] = useState<QuestionDetail | null>(null);
  const [kind, setKind] = useState<'ANSWER' | 'FOLLOWUP'>('ANSWER');
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [posting, setPosting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [waitingForAi, setWaitingForAi] = useState(false);

  async function load() {
    if (!courseId) return;
    const data = await api.get<QuestionDetail>(`/courses/${courseId}/questions/${questionId}`);
    setQuestion(data);
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId, questionId]);

  async function handlePost(e: React.FormEvent) {
    e.preventDefault();
    if (!courseId) return;
    setPosting(true);
    setError('');
    try {
      const updated = await api.post<QuestionDetail>(
        `/courses/${courseId}/questions/${questionId}/posts`,
        { kind, body }
      );
      setQuestion(updated);
      setBody('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to post');
    } finally {
      setPosting(false);
    }
  }

  async function toggleAccepted(postId: number, next: boolean) {
    if (!courseId) return;
    setBusy(true);
    try {
      const updated = await api.patch<QuestionDetail>(
        `/courses/${courseId}/questions/${questionId}/posts/${postId}/accept`,
        { is_accepted: next }
      );
      setQuestion(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update');
    } finally {
      setBusy(false);
    }
  }

  async function toggleThreadOpen() {
    if (!courseId || !question) return;
    setBusy(true);
    try {
      const action = question.status === 'OPEN' ? 'close' : 'reopen';
      const updated = await api.post<QuestionDetail>(
        `/courses/${courseId}/questions/${questionId}/${action}`
      );
      setQuestion(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update thread status');
    } finally {
      setBusy(false);
    }
  }

  // Ask for an AI answer, then poll until the post appears. The slowest task is
  // 20 s of embedding plus 150 s of generation (design 4.2.4), so wait up to 180 s.
  async function retryAiAnswer() {
    if (!courseId) return;
    setError('');
    setWaitingForAi(true);
    try {
      await api.post(`/courses/${courseId}/questions/${questionId}/ai-answer`);
      const deadline = Date.now() + 180_000;
      while (Date.now() < deadline) {
        await new Promise((resolve) => setTimeout(resolve, 3000));
        const data = await api.get<QuestionDetail>(
          `/courses/${courseId}/questions/${questionId}`
        );
        setQuestion(data);
        if (data.posts.some((p) => p.author_role === 'AI')) return;
      }
      setError('No AI answer yet. The question may not match the course materials.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to request an AI answer');
    } finally {
      setWaitingForAi(false);
    }
  }

  if (!question)
    return (
      <div className="mx-auto max-w-3xl space-y-4 px-6 py-8" aria-label="Loading question">
        <div className="shimmer h-8 w-1/2" />
        <div className="shimmer h-40" />
      </div>
    );

  const replies = question.posts.length;

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-6 py-8">
      <Link to="/questions" className="inline-flex items-center gap-1.5 text-sm font-medium text-fg-muted hover:text-fg">
        <ArrowLeft size={16} aria-hidden="true" /> All questions
      </Link>
      <Card className="p-6">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={question.status === 'OPEN' ? 'success' : 'outline'}>{question.status}</Badge>
          {question.categories.map((c) => (
            <Badge key={c.id} variant="neutral">
              {c.name}
            </Badge>
          ))}
          <span className="ml-auto">
            <Tip label={question.status === 'OPEN' ? 'Close thread' : 'Reopen thread'}>
              <Button
                size="sm"
                variant="outline"
                disabled={busy}
                onClick={toggleThreadOpen}
                aria-label={question.status === 'OPEN' ? 'Close thread' : 'Reopen thread'}
              >
                {question.status === 'OPEN' ? <Lock size={16} /> : <LockOpen size={16} />}
              </Button>
            </Tip>
          </span>
        </div>
        <h2 className="mt-3 font-display text-3xl font-bold leading-tight text-fg">{question.title}</h2>
        <div className="mt-3 flex items-center gap-3">
          <Avatar name={question.author.display_name} role="STUDENT" />
          <p className="text-sm text-fg-muted">
            <span className="font-semibold text-fg-secondary">{question.author.display_name}</span> asked{' '}
            {timeAgo(question.created_at)}
          </p>
        </div>
        <p className="mt-4 whitespace-pre-wrap leading-relaxed text-fg">{question.body}</p>
      </Card>

      {error && <p className="text-danger-text text-sm">{error}</p>}

      {question.status === 'OPEN' && !question.posts.some((p) => p.author_role === 'AI') && (
        <div className="flex items-center gap-3 rounded-2xl border-[1.5px] border-dashed border-ai/60 bg-ai-subtle/50 px-4 py-3">
          <p className="flex-1 text-sm font-medium text-ai-text">No AI answer on this question yet.</p>
          <Button variant="outline" size="sm" disabled={waitingForAi} onClick={retryAiAnswer}>
            <RefreshCw size={14} className={waitingForAi ? 'animate-spin' : ''} aria-hidden="true" />
            {waitingForAi ? 'Waiting for AI answer…' : 'Retry AI answer'}
          </Button>
        </div>
      )}

      <h3 className="flex items-center gap-3 font-display text-xl font-semibold text-fg">
        {replies} {replies === 1 ? 'reply' : 'replies'}
        <span className="h-px flex-1 bg-border" aria-hidden="true" />
      </h3>

      <div className="stagger space-y-4">
        {question.posts.map((post) => (
          <PostCard
            key={post.id}
            post={post}
            actions={
              post.kind === 'ANSWER' && (
                <Button
                  size="sm"
                  variant={post.is_accepted ? 'default' : 'outline'}
                  disabled={busy}
                  onClick={() => toggleAccepted(post.id, !post.is_accepted)}
                >
                  {post.is_accepted ? <CheckCircle2 size={14} /> : <ShieldCheck size={14} />}
                  {post.is_accepted ? 'Verified' : 'Mark verified'}
                </Button>
              )
            }
          />
        ))}
        {question.posts.length === 0 && (
          <Card className="border-dashed px-6 py-8 text-center font-hand text-2xl text-fg-muted">
            No replies yet.
          </Card>
        )}
      </div>

      {question.status === 'OPEN' ? (
        <Composer
          kind={kind}
          setKind={setKind}
          body={body}
          setBody={setBody}
          onSubmit={handlePost}
          posting={posting}
          error=""
        />
      ) : (
        <p className="flex items-center gap-2 rounded-xl bg-surface-hover px-4 py-3 text-sm text-fg-secondary">
          <Lock size={16} aria-hidden="true" /> This thread is closed. Reopen it above to add more posts.
        </p>
      )}
    </div>
  );
}

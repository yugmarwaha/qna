import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Lock } from 'lucide-react';
import { api } from '../lib/api';
import { useCourse } from '../lib/CourseContext';
import type { QuestionDetail } from '../lib/types';
import { Card } from '../components/ui/card';
import { Badge } from '../components/ui/badge';
import Composer from '../components/Composer';
import PostCard, { Avatar } from '../components/PostCard';
import { timeAgo } from '../lib/utils';

export default function QuestionDetailPage() {
  const { courseId } = useCourse();
  const { questionId } = useParams();
  const [question, setQuestion] = useState<QuestionDetail | null>(null);
  const [kind, setKind] = useState<'ANSWER' | 'FOLLOWUP'>('FOLLOWUP');
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [posting, setPosting] = useState(false);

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

      <h3 className="flex items-center gap-3 font-display text-xl font-semibold text-fg">
        {replies} {replies === 1 ? 'reply' : 'replies'}
        <span className="h-px flex-1 bg-border" aria-hidden="true" />
      </h3>

      <div className="stagger space-y-4">
        {question.posts.map((post) => (
          <PostCard key={post.id} post={post} />
        ))}
        {question.posts.length === 0 && (
          <Card className="border-dashed px-6 py-8 text-center font-hand text-2xl text-fg-muted">
            No replies yet. Be the first to help!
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
          error={error}
        />
      ) : (
        <p className="flex items-center gap-2 rounded-xl bg-surface-hover px-4 py-3 text-sm text-fg-secondary">
          <Lock size={16} aria-hidden="true" /> Course staff closed this thread. It no longer accepts new posts.
        </p>
      )}
    </div>
  );
}

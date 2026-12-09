import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import PageHeader from '../components/PageHeader';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader } from '../components/ui/card';

interface Course {
  id: number;
  name: string;
  semester: string;
}

interface UserWithAccess {
  id: string;
  username: string | null;
  netid: string | null;
  display_name: string | null;
  email: string | null;
  role: string;
  course_access: { course_id: number; role: string }[];
}

export default function UserDetailPage() {
  const { userId } = useParams();
  const [user, setUser] = useState<UserWithAccess | null>(null);
  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourse, setSelectedCourse] = useState('');
  const [selectedRole, setSelectedRole] = useState<'STUDENT' | 'STAFF'>('STUDENT');
  const [error, setError] = useState('');

  async function load() {
    const [u, c] = await Promise.all([
      api.get<UserWithAccess>(`/admin/users/${userId}`),
      api.get<Course[]>('/admin/courses'),
    ]);
    setUser(u);
    setCourses(c);
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId]);

  async function grantAccess(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCourse) return;
    setError('');
    try {
      await api.post(`/admin/users/${userId}/course-access`, {
        course_id: Number(selectedCourse),
        role: selectedRole,
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to grant access');
    }
  }

  async function revokeAccess(courseId: number) {
    await api.delete(`/admin/users/${userId}/course-access/${courseId}`);
    await load();
  }

  if (!user) return <p className="px-8 py-10 text-fg-muted">Loading…</p>;

  const courseName = (id: number) => courses.find((c) => c.id === id)?.name ?? `Course ${id}`;

  return (
    <div className="mx-auto max-w-3xl px-8 py-8">
      <Link to="/users" className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-fg-muted hover:text-fg">
        <ArrowLeft size={16} aria-hidden="true" /> All users
      </Link>
      <PageHeader
        eyebrow={user.role}
        title={user.display_name || user.username || user.netid || 'User'}
        subtitle={`${user.username ? `@${user.username}` : user.netid} · ${user.email ?? 'no email'}`}
      />

      <Card className="mb-8">
        <CardHeader>
          <h3 className="font-display text-xl font-semibold text-fg">Grant Course Access</h3>
        </CardHeader>
        <CardContent>
          <form onSubmit={grantAccess} className="flex gap-3 flex-wrap items-center">
            <select
              value={selectedCourse}
              onChange={(e) => setSelectedCourse(e.target.value)}
              className="rounded-xl border-[1.5px] border-border-strong hover:border-fg-muted bg-surface-field px-3 py-2 text-fg flex-1 min-w-40"
            >
              <option value="">Select a course…</option>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.semester})
                </option>
              ))}
            </select>
            <select
              value={selectedRole}
              onChange={(e) => setSelectedRole(e.target.value as 'STUDENT' | 'STAFF')}
              className="rounded-xl border-[1.5px] border-border-strong hover:border-fg-muted bg-surface-field px-3 py-2 text-fg"
            >
              <option value="STUDENT">Student</option>
              <option value="STAFF">Staff</option>
            </select>
            <Button type="submit">Grant</Button>
          </form>
          {error && <p className="text-danger-text text-sm mt-2">{error}</p>}
        </CardContent>
      </Card>

      <h3 className="font-display text-xl font-semibold text-fg mb-3">Course Access</h3>
      {user.course_access.length === 0 ? (
        <Card className="border-dashed px-6 py-8 text-center">
          <p className="font-hand text-2xl font-bold text-fg">No course access yet</p>
          <p className="text-sm text-fg-muted">Use Grant above to add this user to a course.</p>
        </Card>
      ) : (
        <div className="space-y-2">
          {user.course_access.map((access) => (
            <Card key={access.course_id} className="flex items-center justify-between px-6 py-3">
              <div>
                <p className="font-medium text-fg">{courseName(access.course_id)}</p>
                <p className="text-fg-muted text-sm">{access.role}</p>
              </div>
              <Button variant="outline" size="sm" aria-label="Remove access" onClick={() => revokeAccess(access.course_id)}>
                <Trash2 size={14} />
              </Button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

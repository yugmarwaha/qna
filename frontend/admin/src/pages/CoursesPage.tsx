import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, Users, Pencil } from 'lucide-react';
import { api } from '../lib/api';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader } from '../components/ui/card';
import { Input } from '../components/ui/input';
import { Badge } from '../components/ui/badge';
import PageHeader from '../components/PageHeader';
import Tip from '../components/Tip';

interface Course {
  id: number;
  name: string;
  semester: string;
  created_at: string;
}

export default function CoursesPage() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [filter, setFilter] = useState('');
  const [name, setName] = useState('');
  const [semester, setSemester] = useState('');
  const [saving, setSaving] = useState(false);
  const [editingCourse, setEditingCourse] = useState<Course | null>(null);
  const [editName, setEditName] = useState('');
  const [editSemester, setEditSemester] = useState('');
  const [editSaving, setEditSaving] = useState(false);
  const navigate = useNavigate();

  async function load() {
    try {
      const data = await api.get<Course[]>('/admin/courses');
      setCourses(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load courses');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api.post('/admin/courses', { name, semester });
      setName('');
      setSemester('');
      setShowForm(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create course');
    } finally {
      setSaving(false);
    }
  }

  function startEdit(c: Course) {
    setEditingCourse(c);
    setEditName(c.name);
    setEditSemester(c.semester);
    setShowForm(false);
  }

  async function handleEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editingCourse) return;
    setEditSaving(true);
    setError('');
    try {
      await api.put(`/admin/courses/${editingCourse.id}`, { name: editName, semester: editSemester });
      setEditingCourse(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update course');
    } finally {
      setEditSaving(false);
    }
  }

  const visible = courses.filter((c) =>
    `${c.name} ${c.semester}`.toLowerCase().includes(filter.trim().toLowerCase())
  );

  return (
    <div className="mx-auto max-w-5xl px-8 py-8">
      <PageHeader
        title="Courses"
        subtitle={`${courses.length} course${courses.length === 1 ? '' : 's'}. Open a roster to add students and staff.`}
        actions={
          <Button onClick={() => { setShowForm(!showForm); setEditingCourse(null); }}>
            <Plus size={16} /> New Course
          </Button>
        }
      />

      {error && <p className="text-danger-text mb-4 text-sm">{error}</p>}

      {showForm && (
        <Card className="anim-screen mb-8">
          <CardHeader><h3 className="font-display text-xl font-semibold text-fg">Create Course</h3></CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="flex gap-3 flex-wrap">
              <Input
                placeholder="Course name (e.g. CS 537)"
                aria-label="Course name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="flex-1 min-w-48"
                required
              />
              <Input
                placeholder="Semester (e.g. Fall 2026)"
                aria-label="Semester"
                value={semester}
                onChange={(e) => setSemester(e.target.value)}
                className="flex-1 min-w-48"
                required
              />
              <Button type="submit" disabled={saving}>{saving ? 'Creating…' : 'Create'}</Button>
              <Button type="button" variant="ghost" onClick={() => setShowForm(false)}>Cancel</Button>
            </form>
          </CardContent>
        </Card>
      )}

      {editingCourse && (
        <Card className="anim-screen mb-8">
          <CardHeader><h3 className="font-display text-xl font-semibold text-fg">Edit Course</h3></CardHeader>
          <CardContent>
            <form onSubmit={handleEdit} className="flex gap-3 flex-wrap">
              <Input
                placeholder="Course name"
                aria-label="Course name"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="flex-1 min-w-48"
                required
              />
              <Input
                placeholder="Semester"
                aria-label="Semester"
                value={editSemester}
                onChange={(e) => setEditSemester(e.target.value)}
                className="flex-1 min-w-48"
                required
              />
              <Button type="submit" disabled={editSaving}>{editSaving ? 'Saving…' : 'Save'}</Button>
              <Button type="button" variant="ghost" onClick={() => setEditingCourse(null)}>Cancel</Button>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="relative mb-4 max-w-sm">
        <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-fg-muted" />
        <Input
          placeholder="Filter courses…"
          aria-label="Filter courses"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="pl-10"
        />
      </div>

      <Card>
        <div className="hidden grid-cols-[1fr_140px_220px] gap-4 rounded-t-2xl border-b border-border bg-surface-hover px-6 py-3 text-xs font-semibold uppercase tracking-widest text-fg-muted sm:grid">
          <span>Course</span>
          <span>Semester</span>
          <span className="text-right">Actions</span>
        </div>
        {loading ? (
          <div className="space-y-4 p-6" aria-label="Loading courses">
            {[0, 1, 2].map((i) => (
              <div key={i} className="shimmer h-10" />
            ))}
          </div>
        ) : visible.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <p className="font-display text-xl font-semibold text-fg">
              {courses.length === 0 ? 'No courses yet' : 'No course matches'}
            </p>
            <p className="mt-1 text-fg-muted">
              {courses.length === 0 ? 'Use New Course to create the first one.' : 'Try a different word.'}
            </p>
          </div>
        ) : (
          <ul className="stagger divide-y divide-border">
            {visible.map((c) => (
              <li
                key={c.id}
                className="grid items-center gap-x-4 gap-y-3 px-6 py-4 transition-colors last:rounded-b-2xl hover:bg-surface-hover sm:grid-cols-[1fr_140px_220px]"
              >
                <div className="min-w-0">
                  <p className="truncate font-display text-lg font-semibold text-fg">{c.name}</p>
                  <p className="text-sm text-fg-muted">
                    Created {new Date(c.created_at).toLocaleDateString(undefined, { dateStyle: 'medium' })}
                  </p>
                </div>
                <div>
                  <Badge variant="default">{c.semester}</Badge>
                </div>
                <div className="flex justify-start gap-2 sm:justify-end">
                  <Tip label="Edit course">
                    <Button variant="outline" size="sm" onClick={() => startEdit(c)} aria-label={`Edit ${c.name}`}>
                      <Pencil size={16} />
                    </Button>
                  </Tip>
                  <Tip label="Open roster">
                    <Button size="sm" onClick={() => navigate(`/courses/${c.id}/roster`)} aria-label={`Open roster for ${c.name}`}>
                      <Users size={16} />
                    </Button>
                  </Tip>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

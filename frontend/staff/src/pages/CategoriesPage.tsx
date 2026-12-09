import { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import { useCourse } from '../lib/CourseContext';
import type { Category } from '../lib/types';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import Tip from '../components/Tip';
import { Input } from '../components/ui/input';
import { Textarea } from '../components/ui/textarea';

export default function CategoriesPage() {
  const { courseId } = useCourse();
  const [categories, setCategories] = useState<Category[]>([]);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  async function load() {
    if (!courseId) return;
    const data = await api.get<Category[]>(`/courses/${courseId}/categories`);
    setCategories(data);
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!courseId) return;
    setSaving(true);
    setError('');
    try {
      await api.post(`/courses/${courseId}/categories`, { name, description });
      setName('');
      setDescription('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create category');
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(categoryId: number) {
    if (!courseId) return;
    await api.delete(`/courses/${courseId}/categories/${categoryId}`);
    await load();
  }

  return (
    <div className="px-6 py-8 max-w-6xl mx-auto">
      <div className="mb-6">
        <h2 className="font-display text-4xl font-bold text-fg">Categories</h2>
        <p className="mt-1 max-w-2xl text-fg-muted">
          Topics students pick when they ask a question. Every question needs at least one.
        </p>
      </div>

      <div className="grid items-start gap-8 lg:grid-cols-[340px_1fr]">
        <Card className="p-5 lg:sticky lg:top-24">
          <h3 className="font-display text-xl font-semibold text-fg">New category</h3>
          <form onSubmit={handleCreate} className="mt-4 space-y-3">
            <Input
              placeholder="Category name"
              aria-label="Category name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <Textarea
              placeholder="Description (optional)"
              aria-label="Description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
            />
            {error && <p className="text-danger-text text-sm">{error}</p>}
            <Button type="submit" disabled={saving} className="w-full">
              <Plus size={16} aria-hidden="true" /> {saving ? 'Creating…' : 'Create category'}
            </Button>
          </form>
        </Card>

        <section>
          <div className="mb-3 flex items-baseline justify-between">
            <h3 className="font-display text-2xl font-semibold text-fg">Your categories</h3>
            <span className="text-sm text-fg-muted">
              {categories.length} categor{categories.length === 1 ? 'y' : 'ies'}
            </span>
          </div>
          {categories.length === 0 && (
            <Card className="border-dashed px-6 py-10 text-center">
              <p className="font-hand text-3xl font-bold text-fg">No categories yet</p>
              <p className="text-fg-muted">Students cannot post until you add one.</p>
            </Card>
          )}
          <div className="stagger space-y-3">
            {categories.map((c) => (
              <Card key={c.id} className="flex items-center justify-between gap-4 px-5 py-4">
                <div className="min-w-0">
                  <p className="font-display text-lg font-semibold text-fg">{c.name}</p>
                  {c.description && <p className="text-sm text-fg-muted">{c.description}</p>}
                </div>
                <Tip label="Delete category">
                  <Button variant="outline" size="sm" onClick={() => handleDelete(c.id)} aria-label={`Delete ${c.name}`}>
                    <Trash2 size={16} />
                  </Button>
                </Tip>
              </Card>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

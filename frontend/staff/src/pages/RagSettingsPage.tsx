import { useEffect, useState } from 'react';
import { Check, Layers, Plus, Save, Scissors, Sparkles, Trash2, X } from 'lucide-react';
import Tip from '../components/Tip';
import { api } from '../lib/api';
import { useCourse } from '../lib/CourseContext';
import type { ChunkingConfig, Profile, RagSettings } from '../lib/types';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { Input } from '../components/ui/input';
import { Textarea } from '../components/ui/textarea';

type Kind = 'web' | 'markdown' | 'pdf';
const KINDS: { key: Kind; label: string }[] = [
  { key: 'web', label: 'Web pages' },
  { key: 'markdown', label: 'Markdown files' },
  { key: 'pdf', label: 'PDF files' },
];

const DEFAULT_WINDOW: ChunkingConfig = { method: 'sliding_window', chunk_size: 180, chunk_overlap: 30 };
const DEFAULT_SEMANTIC: ChunkingConfig = {
  method: 'semantic',
  unit: 'sentence',
  similarity_threshold: 0.6,
  max_size: 180,
  fallback: { chunk_size: 120, chunk_overlap: 20 },
};

const selectClass =
  'w-full rounded-xl border-[1.5px] border-border-strong hover:border-fg-muted bg-surface-field px-3 py-2 text-fg';

function NumberField({
  label,
  value,
  step,
  onChange,
}: {
  label: string;
  value: number;
  step?: number;
  onChange: (n: number) => void;
}) {
  return (
    <label className="block text-sm font-medium text-fg-secondary">
      {label}
      <Input
        type="number"
        step={step ?? 1}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-1"
      />
    </label>
  );
}

function ChunkingEditor({
  label,
  value,
  onChange,
}: {
  label: string;
  value: ChunkingConfig;
  onChange: (next: ChunkingConfig) => void;
}) {
  return (
    <fieldset className="space-y-3 rounded-2xl border-[1.5px] border-border bg-surface p-4">
      <legend className="flex items-center gap-1.5 px-2 text-sm font-semibold text-fg">
        <Scissors size={14} aria-hidden="true" /> {label}
      </legend>
      <label className="block text-sm text-fg-secondary">
        Method
        <select
          value={value.method}
          onChange={(e) =>
            onChange(e.target.value === 'semantic' ? DEFAULT_SEMANTIC : DEFAULT_WINDOW)
          }
          className={`${selectClass} mt-1`}
        >
          <option value="sliding_window">Sliding window</option>
          <option value="semantic">Semantic</option>
        </select>
      </label>
      {value.method === 'sliding_window' ? (
        <div className="grid grid-cols-2 gap-3">
          <NumberField
            label="Chunk size (words)"
            value={value.chunk_size}
            onChange={(n) => onChange({ ...value, chunk_size: n })}
          />
          <NumberField
            label="Overlap (words)"
            value={value.chunk_overlap}
            onChange={(n) => onChange({ ...value, chunk_overlap: n })}
          />
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3">
          <NumberField
            label="Similarity threshold (0–1)"
            step={0.05}
            value={value.similarity_threshold}
            onChange={(n) => onChange({ ...value, similarity_threshold: n })}
          />
          <NumberField
            label="Max size (words)"
            value={value.max_size}
            onChange={(n) => onChange({ ...value, max_size: n })}
          />
          <NumberField
            label="Fallback chunk size"
            value={value.fallback.chunk_size}
            onChange={(n) => onChange({ ...value, fallback: { ...value.fallback, chunk_size: n } })}
          />
          <NumberField
            label="Fallback overlap"
            value={value.fallback.chunk_overlap}
            onChange={(n) =>
              onChange({ ...value, fallback: { ...value.fallback, chunk_overlap: n } })
            }
          />
        </div>
      )}
    </fieldset>
  );
}

export default function RagSettingsPage() {
  const { courseId } = useCourse();
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [models, setModels] = useState<string[]>([]);
  const [modelsError, setModelsError] = useState('');
  const [settings, setSettings] = useState<RagSettings | null>(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  // New profile form
  const [name, setName] = useState('');
  const [model, setModel] = useState('');
  const [prefix, setPrefix] = useState('');
  const [chunking, setChunking] = useState<Record<Kind, ChunkingConfig>>({
    web: DEFAULT_WINDOW,
    markdown: DEFAULT_WINDOW,
    pdf: DEFAULT_WINDOW,
  });

  async function load() {
    if (!courseId) return;
    const [prof, set] = await Promise.all([
      api.get<Profile[]>(`/courses/${courseId}/rag/profiles`),
      api.get<RagSettings>(`/courses/${courseId}/rag/settings`),
    ]);
    setProfiles(prof);
    setSettings(set);
  }

  useEffect(() => {
    setError('');
    load().catch((err) => setError(err instanceof Error ? err.message : 'Failed to load'));
    if (courseId) {
      api
        .get<{ models: string[] }>(`/courses/${courseId}/rag/embedding-models`)
        .then((r) => {
          setModels(r.models);
          setModelsError('');
          setModel((current) => current || r.models[0] || '');
        })
        .catch((err) =>
          setModelsError(err instanceof Error ? err.message : 'Embedding models unavailable')
        );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId]);

  async function run(action: () => Promise<unknown>, fallback: string, done?: string) {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await action();
      await load();
      if (done) setMessage(done);
    } catch (err) {
      setError(err instanceof Error ? err.message : fallback);
    } finally {
      setBusy(false);
    }
  }

  function handleCreateProfile(e: React.FormEvent) {
    e.preventDefault();
    void run(async () => {
      await api.post(`/courses/${courseId}/rag/profiles`, {
        name: name.trim(),
        embedding_model: model,
        query_prefix: prefix,
        chunking,
      });
      setName('');
      setPrefix('');
    }, 'Failed to create profile', 'Profile created. Sync resources to fill it.');
  }

  function handleDeleteProfile(p: Profile) {
    if (!window.confirm(`Delete profile "${p.name}" and its chunks?`)) return;
    void run(() => api.delete(`/courses/${courseId}/rag/profiles/${p.id}`), 'Failed to delete');
  }

  function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    void run(
      async () => {
        const saved = await api.put<RagSettings>(`/courses/${courseId}/rag/settings`, settings);
        setSettings(saved);
      },
      'Failed to save settings',
      'Settings saved.'
    );
  }

  return (
    <div className="px-6 py-8 max-w-6xl mx-auto space-y-6">
      <div>
        <h2 className="font-display text-4xl font-bold text-fg">RAG settings</h2>
        <p className="mt-1 max-w-2xl text-fg-muted">
          Control when the AI assistant answers, which materials it reads and how careful it is.
        </p>
      </div>
      {error && <p role="alert" className="text-danger-text text-sm">{error}</p>}
      {message && <p role="status" className="text-success-text text-sm">{message}</p>}

      {settings && (
        <Card>
          <form onSubmit={handleSaveSettings}>
            <div className="flex items-center gap-4 border-b border-border p-6">
              <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-ai-subtle text-ai-text">
                <Sparkles size={22} aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <h3 id="auto-answer-label" className="font-display text-xl font-semibold text-fg">
                  Answer new questions automatically
                </h3>
                <p className="text-sm text-fg-muted">
                  {settings.enabled ? 'On. The AI replies to every new question.' : 'Off. Questions wait for people.'}
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={settings.enabled}
                aria-labelledby="auto-answer-label"
                onClick={() => setSettings({ ...settings, enabled: !settings.enabled })}
                className={`relative h-8 w-14 shrink-0 rounded-full border-[1.5px] transition-colors duration-200 ${
                  settings.enabled ? 'border-accent bg-accent' : 'border-border-strong bg-surface-hover'
                }`}
              >
                <span
                  className={`absolute left-0.5 top-0.5 grid h-6 w-6 place-items-center rounded-full shadow-card transition-transform duration-200 ${
                    settings.enabled ? 'translate-x-6 bg-surface-raised text-accent-text' : 'bg-fg-muted text-surface'
                  }`}
                >
                  {settings.enabled ? <Check size={14} aria-hidden="true" /> : <X size={14} aria-hidden="true" />}
                </span>
              </button>
            </div>

            <div className="space-y-6 p-6">
              <div className="grid gap-5 sm:grid-cols-2">
                <label className="block text-sm font-semibold text-fg-secondary">
                  Active profile
                  <select
                    value={settings.active_profile_id ?? ''}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        active_profile_id: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                    className={`${selectClass} mt-1 font-normal`}
                  >
                    <option value="">None</option>
                    {profiles.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm font-semibold text-fg-secondary">
                  Generation model
                  <Input
                    value={settings.generation_model}
                    onChange={(e) => setSettings({ ...settings, generation_model: e.target.value })}
                    required
                    className="mt-1 font-normal"
                  />
                </label>
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <label htmlFor="similarity-threshold" className="text-sm font-semibold text-fg-secondary">
                    Similarity threshold
                  </label>
                  <span className="rounded-full bg-ai-subtle px-3 py-0.5 font-display font-bold text-ai-text">
                    {settings.similarity_threshold.toFixed(2)}
                  </span>
                </div>
                <input
                  id="similarity-threshold"
                  type="range"
                  min={0}
                  max={1}
                  step={0.01}
                  value={settings.similarity_threshold}
                  onChange={(e) => setSettings({ ...settings, similarity_threshold: Number(e.target.value) })}
                  className="mt-3 h-2 w-full cursor-pointer accent-accent"
                />
                <div className="mt-1 flex justify-between text-xs font-medium text-fg-muted">
                  <span>Answers more often</span>
                  <span>Answers only when sure</span>
                </div>
              </div>

              <label className="block text-sm font-semibold text-fg-secondary">
                System prompt
                <Textarea
                  value={settings.system_prompt}
                  onChange={(e) => setSettings({ ...settings, system_prompt: e.target.value })}
                  rows={6}
                  maxLength={10000}
                  required
                  className="mt-1 font-normal"
                />
              </label>
            </div>

            <div className="flex justify-end border-t border-border px-6 py-4">
              <Button type="submit" disabled={busy}>
                <Save size={16} aria-hidden="true" /> Save settings
              </Button>
            </div>
          </form>
        </Card>
      )}

      <Card className="p-6">
        <div className="mb-4 flex items-baseline justify-between">
          <h3 className="font-display text-2xl font-semibold text-fg">Ingestion profiles</h3>
          <span className="text-sm text-fg-muted">
            {profiles.length} profile{profiles.length === 1 ? '' : 's'}
          </span>
        </div>
        <p className="mb-4 max-w-2xl text-sm text-fg-muted">
          A profile says how resources are cut into chunks and which embedding model reads them. Sync a
          resource to a profile before the AI can use it.
        </p>
        {settings !== null && profiles.length === 0 && (
          <div className="flex flex-col items-center gap-1 rounded-2xl border-[1.5px] border-dashed border-border-strong px-6 py-8 text-center">
            <Layers size={30} className="text-accent-text" aria-hidden="true" />
            <p className="font-hand text-2xl font-bold text-fg">No profiles yet</p>
            <p className="text-sm text-fg-muted">Create one below.</p>
          </div>
        )}
        <div className="space-y-3">
          {profiles.map((p) => (
            <div key={p.id} className="flex items-start gap-4 rounded-2xl border-[1.5px] border-border p-4">
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent-subtle text-accent-text">
                <Layers size={18} aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="font-display text-lg font-semibold text-fg">{p.name}</p>
                <p className="truncate text-sm text-fg-muted">{p.embedding_model}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {KINDS.map((k) => (
                    <span key={k.key} className="rounded-full bg-surface-hover px-3 py-0.5 text-xs font-medium text-fg-secondary">
                      {k.label}: {p.chunking[k.key].method.replace('_', ' ')}
                    </span>
                  ))}
                </div>
              </div>
              <Tip label="Delete profile">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() => handleDeleteProfile(p)}
                  aria-label={`Delete profile ${p.name}`}
                >
                  <Trash2 size={16} />
                </Button>
              </Tip>
            </div>
          ))}
        </div>
      </Card>

      <Card className="p-6">
        <h3 className="mb-4 font-display text-2xl font-semibold text-fg">New profile</h3>
        <form onSubmit={handleCreateProfile} className="space-y-5">
          <div className="grid gap-5 sm:grid-cols-2">
            <label className="block text-sm font-semibold text-fg-secondary">
              Name
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                maxLength={100}
                className="mt-1 font-normal"
              />
            </label>
            <label className="block text-sm font-semibold text-fg-secondary">
              Embedding model
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                required
                className={`${selectClass} mt-1 font-normal`}
              >
                {models.length === 0 && (
                  <option value="">{modelsError ? 'No models available' : 'Loading…'}</option>
                )}
                {models.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
              {modelsError && <span className="mt-1 block text-danger-text">{modelsError}</span>}
            </label>
          </div>
          <label className="block text-sm font-semibold text-fg-secondary">
            Query prefix (optional)
            <Input value={prefix} onChange={(e) => setPrefix(e.target.value)} className="mt-1 font-normal" />
          </label>
          <div className="grid gap-4 lg:grid-cols-3">
            {KINDS.map((k) => (
              <ChunkingEditor
                key={k.key}
                label={k.label}
                value={chunking[k.key]}
                onChange={(next) => setChunking((c) => ({ ...c, [k.key]: next }))}
              />
            ))}
          </div>
          <div className="flex justify-end border-t border-border pt-5">
            <Button type="submit" disabled={busy || !model}>
              <Plus size={16} aria-hidden="true" /> Create profile
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

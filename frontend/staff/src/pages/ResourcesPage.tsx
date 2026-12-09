import { useEffect, useRef, useState } from 'react';
import { CalendarDays, FileText, GitBranch, Globe, History, Link2, Plus, RefreshCw, Trash2, Upload } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { api } from '../lib/api';
import { useCourse } from '../lib/CourseContext';
import type { IngestionStatus, Profile, Resource } from '../lib/types';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card } from '../components/ui/card';
import { Input } from '../components/ui/input';
import Tip from '../components/Tip';

const TYPE_LABELS: Record<string, string> = {
  SYLLABUS: 'Syllabus',
  SCHEDULE: 'Schedule',
  REPOSITORY: 'Repository',
  HISTORICAL_QA: 'Historical Q&A',
};

const TYPE_ICONS: Record<string, LucideIcon> = {
  SYLLABUS: Globe,
  SCHEDULE: CalendarDays,
  REPOSITORY: GitBranch,
};

const STATUS_VARIANT: Record<IngestionStatus, 'default' | 'success' | 'warning' | 'outline'> = {
  PENDING: 'outline',
  RUNNING: 'warning',
  SUCCEEDED: 'success',
  FAILED: 'default',
};

const POLL_MS = 3000;

function StatusBadge({ status }: { status: IngestionStatus }) {
  // FAILED uses the danger tokens, which Badge has no variant for.
  if (status === 'FAILED') {
    return (
      <span className="inline-flex items-center rounded-full border border-danger px-2.5 py-0.5 text-xs font-medium text-danger-text">
        FAILED
      </span>
    );
  }
  return <Badge variant={STATUS_VARIANT[status]}>{status}</Badge>;
}

function isActive(resource: Resource) {
  return resource.ingestions.some((i) => i.status === 'PENDING' || i.status === 'RUNNING');
}

export default function ResourcesPage() {
  const { courseId } = useCourse();
  const [resources, setResources] = useState<Resource[]>([]);
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [selected, setSelected] = useState<Record<number, number[]>>({}); // resource id -> profile ids
  const [qaProfiles, setQaProfiles] = useState<number[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false); // hides empty messages until the first load

  const [mode, setMode] = useState<'url' | 'file'>('url');

  // Add by URL
  const [urlType, setUrlType] = useState('SYLLABUS');
  const [url, setUrl] = useState('');
  const [urlName, setUrlName] = useState('');

  // Upload
  const [upType, setUpType] = useState('SYLLABUS');
  const [upName, setUpName] = useState('');
  const [upLocation, setUpLocation] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  async function load() {
    if (!courseId) return;
    const [res, prof] = await Promise.all([
      api.get<Resource[]>(`/courses/${courseId}/rag/resources`),
      api.get<Profile[]>(`/courses/${courseId}/rag/profiles`),
    ]);
    setResources(res);
    setProfiles(prof);
    setLoaded(true);
  }

  useEffect(() => {
    setError('');
    load().catch((err) => setError(err instanceof Error ? err.message : 'Failed to load'));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [courseId]);

  // Poll while any ingestion is PENDING or RUNNING.
  const anyActive = resources.some(isActive);
  useEffect(() => {
    if (!anyActive) return;
    const timer = setInterval(() => {
      load().catch(() => undefined);
    }, POLL_MS);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [anyActive, courseId]);

  async function run(action: () => Promise<unknown>, fallback: string) {
    setBusy(true);
    setError('');
    try {
      await action();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : fallback);
    } finally {
      setBusy(false);
    }
  }

  function toggle(list: number[], id: number) {
    return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
  }

  function handleAddUrl(e: React.FormEvent) {
    e.preventDefault();
    void run(async () => {
      await api.post(`/courses/${courseId}/rag/resources`, {
        resource_type: urlType,
        url: url.trim(),
        display_name: urlName.trim(),
      });
      setUrl('');
      setUrlName('');
    }, 'Failed to add resource');
  }

  function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError('Choose a file to upload');
      return;
    }
    void run(async () => {
      const form = new FormData();
      form.append('resource_type', upType);
      form.append('display_name', upName.trim());
      form.append('original_location', upLocation.trim());
      form.append('file', file);
      await api.upload(`/courses/${courseId}/rag/resources/upload`, form);
      setUpName('');
      setUpLocation('');
      if (fileRef.current) fileRef.current.value = '';
    }, 'Failed to upload');
  }

  function handleSync(resource: Resource) {
    const ids = selected[resource.id] ?? [];
    if (ids.length === 0) {
      setError('Select at least one profile to sync');
      return;
    }
    void run(
      () => api.post(`/courses/${courseId}/rag/resources/${resource.id}/sync`, { profile_ids: ids }),
      'Failed to start sync'
    );
  }

  function handleDelete(resource: Resource) {
    if (!window.confirm(`Delete "${resource.display_name}" and its chunks?`)) return;
    void run(
      () => api.delete(`/courses/${courseId}/rag/resources/${resource.id}`),
      'Failed to delete'
    );
  }

  function handleQaSync() {
    if (qaProfiles.length === 0) {
      setError('Select at least one profile to sync Q&A history');
      return;
    }
    void run(
      () => api.post(`/courses/${courseId}/rag/qa-history/sync`, { profile_ids: qaProfiles }),
      'Failed to start Q&A sync'
    );
  }

  function profileChecks(value: number[], onChange: (next: number[]) => void) {
    if (profiles.length === 0) {
      if (!loaded) return null;
      return <span className="text-sm text-fg-muted">No profiles yet. Create one in RAG settings.</span>;
    }
    return (
      <>
        {profiles.map((p) => (
          <label
            key={p.id}
            className="flex cursor-pointer items-center gap-2 rounded-full border-[1.5px] border-border-strong px-3 py-1 text-sm font-medium text-fg-secondary hover:border-fg-muted"
          >
            <input
              className="h-4 w-4 accent-accent"
              type="checkbox"
              checked={value.includes(p.id)}
              onChange={() => onChange(toggle(value, p.id))}
            />
            {p.name}
          </label>
        ))}
      </>
    );
  }

  const qaResource = resources.find((r) => r.resource_type === 'HISTORICAL_QA');
  const otherResources = resources.filter((r) => r.resource_type !== 'HISTORICAL_QA');

  const fieldClass =
    'mt-1 w-full rounded-xl border-[1.5px] border-border-strong bg-surface-field px-3 py-2.5 text-fg hover:border-fg-muted';

  return (
    <div className="px-6 py-8 max-w-6xl mx-auto">
      <div className="mb-6">
        <h2 className="font-display text-4xl font-bold text-fg">Resources</h2>
        <p className="mt-1 max-w-2xl text-fg-muted">
          These are the materials the AI assistant reads to answer questions. Every answer links back
          to the resource it came from.
        </p>
      </div>
      {error && <p role="alert" className="text-danger-text mb-4 text-sm">{error}</p>}

      <div className="grid items-start gap-8 lg:grid-cols-[1fr_360px]">
        <div className="min-w-0 space-y-8">
          <section>
            <div className="mb-3 flex items-baseline justify-between">
              <h3 className="font-display text-2xl font-semibold text-fg">Your resources</h3>
              <span className="text-sm text-fg-muted">
                {otherResources.length} item{otherResources.length === 1 ? '' : 's'}
              </span>
            </div>

            {otherResources.length === 0 && loaded && (
              <Card className="flex flex-col items-center gap-2 border-dashed px-6 py-12 text-center">
                <FileText size={34} className="text-accent-text" aria-hidden="true" />
                <p className="font-hand text-3xl font-bold text-fg">No resources yet</p>
                <p className="max-w-sm text-fg-muted">
                  Add your syllabus, schedule or a code repository, then sync it to a profile so the AI
                  can read it.
                </p>
              </Card>
            )}

            <div className="stagger space-y-4">
              {otherResources.map((r) => {
                const Icon = TYPE_ICONS[r.resource_type] ?? FileText;
                return (
                  <Card key={r.id} className="p-5">
                    <div className="flex items-start gap-4">
                      <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-accent-subtle text-accent-text">
                        <Icon size={20} aria-hidden="true" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="font-display text-lg font-semibold text-fg">{r.display_name}</p>
                          <Badge variant="outline">{TYPE_LABELS[r.resource_type]}</Badge>
                        </div>
                        <p className="truncate text-sm text-fg-muted">
                          {r.origin === 'URL' ? r.url : r.original_location}
                        </p>
                      </div>
                      <Tip label="Delete resource">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={busy || isActive(r)}
                          onClick={() => handleDelete(r)}
                          aria-label={`Delete ${r.display_name}`}
                        >
                          <Trash2 size={16} />
                        </Button>
                      </Tip>
                    </div>

                    {r.ingestions.length > 0 && (
                      <ul className="mt-4 flex flex-wrap gap-2 text-sm">
                        {r.ingestions.map((i) => (
                          <li
                            key={i.profile_id}
                            className="flex flex-wrap items-center gap-2 rounded-xl bg-surface-hover px-3 py-1.5"
                          >
                            <span className="font-medium text-fg-secondary">{i.profile_name}</span>
                            <StatusBadge status={i.status} />
                            {i.status === 'SUCCEEDED' && (
                              <span className="text-fg-muted">{i.chunk_count} chunks</span>
                            )}
                            {i.commit_sha && <span className="text-fg-muted">{i.commit_sha.slice(0, 8)}</span>}
                            {i.error && <span className="text-danger-text">{i.error}</span>}
                          </li>
                        ))}
                      </ul>
                    )}

                    <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-border pt-4">
                      <span className="text-sm font-medium text-fg-muted">Sync to</span>
                      {profileChecks(selected[r.id] ?? [], (next) => setSelected((s) => ({ ...s, [r.id]: next })))}
                      <Button size="sm" disabled={busy} onClick={() => handleSync(r)} className="ml-auto">
                        <RefreshCw size={14} /> Sync
                      </Button>
                    </div>
                  </Card>
                );
              })}
            </div>
          </section>

          <section>
            <h3 className="mb-3 font-display text-2xl font-semibold text-fg">Question history</h3>
            <Card className="p-5">
              <div className="flex items-start gap-4">
                <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-ai-subtle text-ai-text">
                  <History size={20} aria-hidden="true" />
                </span>
                <p className="text-fg-secondary">
                  Verified answers, and staff answers on closed threads, become searchable. Sync again after
                  threads are verified or closed, and after you create a profile.
                </p>
              </div>
              {qaResource && qaResource.ingestions.length > 0 && (
                <ul className="mt-4 flex flex-wrap gap-2 text-sm">
                  {qaResource.ingestions.map((i) => (
                    <li
                      key={i.profile_id}
                      className="flex flex-wrap items-center gap-2 rounded-xl bg-surface-hover px-3 py-1.5"
                    >
                      <span className="font-medium text-fg-secondary">{i.profile_name}</span>
                      <StatusBadge status={i.status} />
                      {i.status === 'SUCCEEDED' && <span className="text-fg-muted">{i.chunk_count} chunks</span>}
                      {i.error && <span className="text-danger-text">{i.error}</span>}
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-border pt-4">
                <span className="text-sm font-medium text-fg-muted">Sync to</span>
                {profileChecks(qaProfiles, setQaProfiles)}
                <Button size="sm" disabled={busy} onClick={handleQaSync} className="ml-auto">
                  <RefreshCw size={14} /> Sync Q&amp;A history
                </Button>
              </div>
            </Card>
          </section>
        </div>

        <aside className="lg:sticky lg:top-24">
          <Card className="p-5">
            <h3 className="font-display text-xl font-semibold text-fg">Add a resource</h3>
            <div className="mt-3 flex gap-1 rounded-xl bg-surface-hover p-1" role="group" aria-label="How to add">
              {([['url', 'From a link', Link2], ['file', 'Upload a file', Upload]] as const).map(([value, label, Icon]) => (
                <button
                  type="button"
                  key={value}
                  aria-pressed={mode === value}
                  onClick={() => setMode(value)}
                  className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg px-2 py-1.5 text-sm font-medium transition-colors ${
                    mode === value ? 'bg-surface-raised text-fg shadow-card' : 'text-fg-secondary hover:text-fg'
                  }`}
                >
                  <Icon size={14} aria-hidden="true" /> {label}
                </button>
              ))}
            </div>

            {mode === 'url' ? (
              <form onSubmit={handleAddUrl} className="mt-4 space-y-3">
                <label className="block text-sm font-medium text-fg-secondary">
                  Type
                  <select value={urlType} onChange={(e) => setUrlType(e.target.value)} className={fieldClass}>
                    <option value="SYLLABUS">Syllabus</option>
                    <option value="SCHEDULE">Schedule</option>
                    <option value="REPOSITORY">Repository</option>
                  </select>
                </label>
                <Input placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} required aria-label="URL" />
                <Input
                  placeholder="Display name"
                  value={urlName}
                  onChange={(e) => setUrlName(e.target.value)}
                  required
                  maxLength={200}
                  aria-label="Display name"
                />
                <Button type="submit" disabled={busy} className="w-full">
                  <Plus size={16} /> Add resource
                </Button>
              </form>
            ) : (
              <form onSubmit={handleUpload} className="mt-4 space-y-3">
                <label className="block text-sm font-medium text-fg-secondary">
                  Type
                  <select value={upType} onChange={(e) => setUpType(e.target.value)} className={fieldClass}>
                    <option value="SYLLABUS">Syllabus (.html)</option>
                    <option value="SCHEDULE">Schedule (.html)</option>
                    <option value="REPOSITORY">Repository (.zip)</option>
                  </select>
                </label>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".html,.htm,.zip"
                  aria-label="File"
                  className="block w-full rounded-xl border-[1.5px] border-dashed border-border-strong p-3 text-sm text-fg-secondary file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-accent-subtle file:px-3 file:py-1.5 file:font-semibold file:text-accent-text hover:border-fg-muted"
                  required
                />
                <Input
                  placeholder="Display name"
                  value={upName}
                  onChange={(e) => setUpName(e.target.value)}
                  required
                  maxLength={200}
                  aria-label="Display name"
                />
                <label className="block text-sm font-medium text-fg-secondary">
                  Where it came from
                  <Input
                    className="mt-1"
                    placeholder="https://… (used for citation links)"
                    value={upLocation}
                    onChange={(e) => setUpLocation(e.target.value)}
                    required
                    aria-label="Original location"
                  />
                </label>
                <Button type="submit" disabled={busy} className="w-full">
                  <Upload size={14} /> Upload
                </Button>
              </form>
            )}
          </Card>
        </aside>
      </div>
    </div>
  );
}

import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronRight, Plus, Search } from 'lucide-react';
import { api } from '../lib/api';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader } from '../components/ui/card';
import { Input } from '../components/ui/input';
import { Badge } from '../components/ui/badge';
import PageHeader from '../components/PageHeader';

interface User {
  id: string;
  username: string | null;
  netid: string | null;
  display_name: string | null;
  email: string | null;
  role: string;
  created_at: string;
  last_login: string | null;
}

export default function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [filter, setFilter] = useState('');
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const navigate = useNavigate();

  async function load() {
    const data = await api.get<User[]>('/admin/users');
    setUsers(data);
  }

  useEffect(() => {
    void load();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError('');
    try {
      await api.post('/admin/users', {
        username,
        display_name: displayName,
        email: email || undefined,
        password,
      });
      setUsername('');
      setDisplayName('');
      setEmail('');
      setPassword('');
      setShowForm(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create user');
    } finally {
      setSaving(false);
    }
  }

  const visible = users.filter((u) =>
    [u.display_name, u.username, u.netid, u.email, u.role]
      .filter(Boolean)
      .some((v) => v!.toLowerCase().includes(filter.trim().toLowerCase()))
  );

  return (
    <div className="mx-auto max-w-5xl px-8 py-8">
      <PageHeader
        eyebrow="Manage"
        title="Users"
        subtitle="Open a user to grant or remove course access. Local accounts are for staff or students without campus SSO."
        actions={
          <Button onClick={() => setShowForm(!showForm)}>
            <Plus size={16} /> New Local Account
          </Button>
        }
      />

      {showForm && (
        <Card className="anim-screen mb-8">
          <CardHeader>
            <h3 className="font-display text-xl font-semibold text-fg">Create Local Account</h3>
            <p className="text-fg-muted text-sm mt-1">
              For course staff or students without campus SSO — e.g. TAs using a shared account.
            </p>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
              <Input placeholder="Username" aria-label="Username" value={username} onChange={(e) => setUsername(e.target.value)} required />
              <Input placeholder="Display name" aria-label="Display name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} required />
              <Input placeholder="Email (optional)" aria-label="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
              <Input type="password" placeholder="Password" aria-label="Password" value={password} onChange={(e) => setPassword(e.target.value)} required />
              {error && <p className="text-danger-text text-sm sm:col-span-2">{error}</p>}
              <div className="sm:col-span-2 flex gap-3">
                <Button type="submit" disabled={saving}>{saving ? 'Creating…' : 'Create'}</Button>
                <Button type="button" variant="ghost" onClick={() => setShowForm(false)}>Cancel</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="relative mb-5 max-w-md">
        <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-fg-muted" />
        <Input
          placeholder="Filter users…"
          aria-label="Filter users"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="pl-10"
        />
      </div>

      <Card className="overflow-hidden">
        <ul className="stagger divide-y divide-border">
          {visible.map((u) => (
            <li key={u.id}>
              <button
                type="button"
                onClick={() => navigate(`/users/${u.id}`)}
                className="flex w-full items-center gap-4 px-6 py-4 text-left transition-colors hover:bg-surface-hover"
              >
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-ai-subtle font-display font-bold text-ai-text" aria-hidden="true">
                  {(u.display_name || u.username || u.netid || '?').slice(0, 2).toUpperCase()}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-semibold text-fg">
                    {u.display_name || u.username || u.netid}
                  </span>
                  <span className="block truncate text-sm text-fg-muted">
                    {u.username ? `@${u.username}` : u.netid}
                    {u.email ? ` · ${u.email}` : ''}
                  </span>
                </span>
                <Badge variant={u.role === 'ADMIN' ? 'ai' : 'default'}>{u.role}</Badge>
                <ChevronRight size={18} className="text-fg-muted" />
              </button>
            </li>
          ))}
          {visible.length === 0 && <li className="px-6 py-10 text-center text-fg-muted">No users match.</li>}
        </ul>
      </Card>
    </div>
  );
}

import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation, useNavigate, NavLink } from 'react-router-dom';
import { BookOpen, Users, LogOut } from 'lucide-react';
import ThemeToggle from './components/ThemeToggle';
import LoginPage from './pages/LoginPage';
import CoursesPage from './pages/CoursesPage';
import RosterPage from './pages/RosterPage';
import UsersPage from './pages/UsersPage';
import UserDetailPage from './pages/UserDetailPage';

function RequireAdmin() {
  const token = localStorage.getItem('token');
  if (!token) return <Navigate to="/login" replace />;
  return <Outlet />;
}

function AdminLayout() {
  const navigate = useNavigate();
  const location = useLocation();

  function logout() {
    localStorage.removeItem('token');
    navigate('/login');
  }

  const linkClass = ({ isActive }: { isActive: boolean }) => `side-link ${isActive ? 'active' : ''}`;

  return (
    <div className="flex min-h-screen">
      <aside className="admin-side sticky top-0 flex h-screen w-64 shrink-0 flex-col p-3">
        <div className="px-3 py-4">
          <span className="inline-flex items-center gap-2.5 font-display text-xl font-bold text-art-fg">
            <span className="grid h-9 w-9 -rotate-6 place-items-center rounded-xl bg-art-mint text-art-mint-ink">
              Q
            </span>
            QnA Admin
          </span>
        </div>
        <p className="side-label mt-4 mb-2 px-3">Manage</p>
        <nav className="space-y-1">
          <NavLink to="/courses" className={linkClass}>
            <BookOpen size={18} /> Courses
          </NavLink>
          <NavLink to="/users" className={linkClass}>
            <Users size={18} /> Users
          </NavLink>
        </nav>
        <div className="mt-auto space-y-1 border-t border-side-line pt-3">
          <button onClick={logout} className="side-btn">
            <LogOut size={18} /> Logout
          </button>
        </div>
      </aside>

      <main className="min-w-0 flex-1">
        <div className="flex h-16 items-center justify-end border-b border-border px-6">
          <ThemeToggle />
        </div>
        <div key={location.pathname} className="anim-screen">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<RequireAdmin />}>
          <Route element={<AdminLayout />}>
            <Route path="/courses" element={<CoursesPage />} />
            <Route path="/courses/:courseId/roster" element={<RosterPage />} />
            <Route path="/users" element={<UsersPage />} />
            <Route path="/users/:userId" element={<UserDetailPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/courses" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

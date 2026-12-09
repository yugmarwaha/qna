import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { BookOpen, LogOut, MessageCircleQuestion, Settings2, Tags } from 'lucide-react';
import Brand from './components/Brand';
import NavIcon from './components/NavIcon';
import Tip from './components/Tip';
import ThemeToggle from './components/ThemeToggle';
import { CourseProvider, useCourse } from './lib/CourseContext';
import LoginPage from './pages/LoginPage';
import QuestionsPage from './pages/QuestionsPage';
import AskQuestionPage from './pages/AskQuestionPage';
import QuestionDetailPage from './pages/QuestionDetailPage';
import CategoriesPage from './pages/CategoriesPage';
import ResourcesPage from './pages/ResourcesPage';
import RagSettingsPage from './pages/RagSettingsPage';

function RequireAuth() {
  const token = localStorage.getItem('token');
  if (!token) return <Navigate to="/login" replace />;
  return <Outlet />;
}

function Layout() {
  const navigate = useNavigate();
  const location = useLocation();
  const { courses, courseId, setCourseId, refresh } = useCourse();

  function logout() {
    localStorage.removeItem('token');
    void refresh(); // clears course state so it doesn't leak into the next login
    navigate('/login');
  }

  return (
    <div className="min-h-screen">
      <header className="z-20 border-b md:sticky md:top-0 border-border bg-surface/90 backdrop-blur-md">
        <div className="max-w-6xl mx-auto px-6 py-3 flex flex-wrap items-center gap-x-6 gap-y-3 lg:flex-nowrap">
          <Brand label="QnA Staff" />
          <nav className="flex flex-wrap items-center gap-1">
            <NavIcon to="/questions" label="Questions" icon={MessageCircleQuestion} />
            <NavIcon to="/categories" label="Categories" icon={Tags} />
            <NavIcon to="/resources" label="Resources" icon={BookOpen} />
            <NavIcon to="/rag-settings" label="RAG settings" icon={Settings2} />
          </nav>
          <div className="flex min-w-0 flex-1 items-center justify-end gap-3 max-sm:order-2 max-sm:basis-full">
            {courses.length === 1 && (
              <span className="max-w-[16rem] truncate rounded-full bg-accent-subtle px-3.5 py-1.5 text-sm font-semibold text-accent-text">
                {courses[0].name}
              </span>
            )}
            {courses.length > 1 && (
              <label className="flex min-w-0 items-center gap-2 whitespace-nowrap text-sm text-fg-muted max-sm:flex-1">
                <span className="hidden xl:inline">Course:</span>
                <select
                  value={courseId ?? ''}
                  onChange={(e) => setCourseId(Number(e.target.value))}
                  aria-label="Course"
                  className="w-full min-w-0 max-w-[15rem] truncate rounded-xl max-sm:max-w-none border-[1.5px] border-border-strong bg-surface-field px-2.5 py-1.5 text-sm text-fg"
                >
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.semester})
                    </option>
                  ))}
                </select>
              </label>
            )}
            <Tip label="Log out">
              <button
                onClick={logout}
                aria-label="Log out"
                className="grid h-10 w-10 place-items-center rounded-full text-fg-secondary transition-colors hover:bg-surface-hover hover:text-fg"
              >
                <LogOut size={19} aria-hidden="true" />
              </button>
            </Tip>
            <ThemeToggle />
          </div>
        </div>
      </header>
      <div key={location.pathname} className="anim-screen">
        <Outlet />
      </div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <CourseProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<RequireAuth />}>
            <Route element={<Layout />}>
              <Route path="/questions" element={<QuestionsPage />} />
              <Route path="/questions/new" element={<AskQuestionPage />} />
              <Route path="/questions/:questionId" element={<QuestionDetailPage />} />
              <Route path="/categories" element={<CategoriesPage />} />
              <Route path="/resources" element={<ResourcesPage />} />
              <Route path="/rag-settings" element={<RagSettingsPage />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/questions" replace />} />
        </Routes>
      </CourseProvider>
    </BrowserRouter>
  );
}

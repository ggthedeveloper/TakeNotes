import { useEffect, useState, type ReactNode } from 'react';
import {
  BarChart3,
  CalendarClock,
  ChevronRight,
  FileDown,
  FilePlus2,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  PenTool,
  PlayCircle,
  Settings,
  Sparkles,
  X,
} from 'lucide-react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { BrandLogo } from '@/components/common/BrandLogo';
import { ThemeToggle } from '@/components/common/ThemeToggle';
import { useCurrentUser } from '@/hooks/useAuth';
import { useAuthStore } from '@/stores/authStore';
import { cn } from '@/utils/cn';

const navGroups = [
  {
    label: 'Workspace',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/library', label: 'Ask My Library', icon: Sparkles },
    ],
  },
  {
    label: 'Study & Practice',
    items: [
      { to: '/study', label: 'Study Workspace', icon: GraduationCap },
      { to: '/revision', label: 'Revision', icon: CalendarClock },
      { to: '/insights', label: 'Academic Insights', icon: BarChart3 },
    ],
  },
  {
    label: 'Creation & Studio',
    items: [
      { to: '/create', label: 'Create Notes', icon: FilePlus2 },
      { to: '/handwriting', label: 'My Handwriting', icon: PenTool },
      { to: '/studio', label: 'Document Studio', icon: FileDown },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/demo', label: 'Interactive Demo', icon: PlayCircle },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
];

const routeTitles: Record<string, { group: string; label: string }> = {
  '/dashboard': { group: 'Workspace', label: 'Dashboard' },
  '/library': { group: 'Workspace', label: 'Ask My Library' },
  '/study': { group: 'Study & Practice', label: 'Study Workspace' },
  '/revision': { group: 'Study & Practice', label: 'Revision' },
  '/insights': { group: 'Study & Practice', label: 'Academic Insights' },
  '/create': { group: 'Creation & Studio', label: 'Create Notes' },
  '/handwriting': { group: 'Creation & Studio', label: 'My Handwriting' },
  '/studio': { group: 'Creation & Studio', label: 'Document Studio' },
  '/demo': { group: 'System', label: 'Interactive Demo' },
  '/settings': { group: 'System', label: 'Settings' },
};

function resolveBreadcrumb(pathname: string): { group: string; label: string } {
  if (routeTitles[pathname]) return routeTitles[pathname];
  if (pathname.startsWith('/projects/')) return { group: 'Workspace', label: 'Course Project' };
  if (pathname.startsWith('/sources/')) return { group: 'Workspace', label: 'Source Workspace' };
  if (pathname.startsWith('/notes/')) return { group: 'Creation & Studio', label: 'Notes Studio' };
  return { group: 'Workspace', label: 'TakeNotes' };
}

export function AppShell({ children }: { children: ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const user = useAuthStore((state) => state.user);
  const clearSession = useAuthStore((state) => state.clearSession);
  const navigate = useNavigate();
  const location = useLocation();

  useCurrentUser();

  useEffect(() => {
    if (!sidebarOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSidebarOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [sidebarOpen]);

  const handleLogout = () => {
    clearSession();
    navigate('/login');
  };

  const crumb = resolveBreadcrumb(location.pathname);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-[#090d16] dark:text-slate-100">
      {/* Mobile Header */}
      <header className="sticky top-0 z-50 flex h-14 items-center justify-between border-b border-slate-200/90 bg-[#FFFDF9]/95 px-4 backdrop-blur-xs lg:hidden dark:border-slate-800/90 dark:bg-[#1A1813]/95">
        <BrandLogo to="/dashboard" />
        <div className="flex items-center gap-1">
          <ThemeToggle />
          <button
            type="button"
            onClick={() => setSidebarOpen((prev) => !prev)}
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-slate-300 dark:hover:bg-slate-800"
            aria-label="Toggle sidebar"
          >
            {sidebarOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </header>

      <div className="mx-auto flex max-w-[1600px]">
        {/* Sidebar */}
        <aside
          className={cn(
            'fixed bottom-0 left-0 top-14 z-40 flex flex-col border-r border-slate-200/90 bg-[#FFFDF9] transition-all duration-200 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 dark:border-slate-800/90 dark:bg-[#1A1813]',
            sidebarCollapsed ? 'lg:w-[72px]' : 'w-64',
            sidebarOpen ? 'translate-x-0' : '-translate-x-full',
          )}
        >
          <div
            className={cn(
              'hidden h-14 items-center border-b border-slate-200/90 lg:flex dark:border-slate-800/90',
              sidebarCollapsed ? 'justify-center px-2' : 'justify-between px-4',
            )}
          >
            {!sidebarCollapsed && <BrandLogo to="/dashboard" />}
            <button
              type="button"
              onClick={() => setSidebarCollapsed((prev) => !prev)}
              className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
              aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {sidebarCollapsed ? (
                <PanelLeftOpen className="h-4 w-4" />
              ) : (
                <PanelLeftClose className="h-4 w-4" />
              )}
            </button>
          </div>

          <nav
            aria-label="Primary navigation"
            className="flex-1 space-y-5 overflow-y-auto px-3 py-4"
          >
            {navGroups.map((group) => (
              <div key={group.label}>
                {!sidebarCollapsed && (
                  <p className="mb-1.5 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                    {group.label}
                  </p>
                )}
                <div className="space-y-0.5">
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        title={sidebarCollapsed ? item.label : undefined}
                        onClick={() => setSidebarOpen(false)}
                        className={({ isActive }) =>
                          cn(
                            'flex items-center rounded-lg py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500',
                            sidebarCollapsed ? 'justify-center px-2' : 'gap-2.5 px-2.5',
                            isActive
                              ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300'
                              : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800/80 dark:hover:text-white',
                          )
                        }
                      >
                        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                        {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
                      </NavLink>
                    );
                  })}
                </div>
              </div>
            ))}
          </nav>

          <div className="border-t border-slate-200/90 p-3 dark:border-slate-800/90">
            {user && !sidebarCollapsed && (
              <div className="mb-2.5 flex items-center gap-2.5 rounded-lg bg-slate-50 px-2.5 py-2 dark:bg-slate-800/60">
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-semibold text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">
                  {(user.name || user.email || 'U').slice(0, 1).toUpperCase()}
                </div>
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-slate-900 dark:text-slate-100">
                    {user.name}
                  </p>
                  <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                    {user.email}
                  </p>
                </div>
              </div>
            )}
            <button
              type="button"
              onClick={handleLogout}
              title={sidebarCollapsed ? 'Sign out' : undefined}
              className={cn(
                'flex w-full items-center rounded-lg py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-rose-50 hover:text-rose-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 dark:text-slate-300 dark:hover:bg-rose-950/40 dark:hover:text-rose-300',
                sidebarCollapsed ? 'justify-center px-2' : 'gap-2.5 px-2.5',
              )}
            >
              <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
              {!sidebarCollapsed && <span>Sign out</span>}
            </button>
          </div>
        </aside>

        {/* Backdrop on mobile */}
        {sidebarOpen && (
          <div
            className="fixed inset-0 z-30 bg-slate-950/40 lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
        )}

        <div className="flex min-w-0 flex-1 flex-col">
          {/* Desktop Top Utility Bar */}
          <div className="hidden h-14 items-center justify-between border-b border-slate-200/80 bg-[#FFFDF9]/85 px-6 backdrop-blur-xs lg:flex dark:border-slate-800/80 dark:bg-[#1A1813]/75">
            <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs">
              <span className="text-slate-500 dark:text-slate-400">{crumb.group}</span>
              <ChevronRight className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              <span className="font-medium text-slate-900 dark:text-slate-100">{crumb.label}</span>
            </nav>
            <div className="flex items-center gap-2">
              <Link
                to="/create"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-[#FFFDF9] px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <FilePlus2 className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                <span>Add Source</span>
              </Link>
              <ThemeToggle />
            </div>
          </div>

          <main className="min-w-0 flex-1 px-4 py-5 sm:px-6 lg:px-8 lg:py-7">{children}</main>
          <footer className="border-t border-slate-200/70 px-4 py-3 text-center text-xs text-slate-500 sm:px-6 lg:px-8 dark:border-slate-800/70 dark:text-slate-400">
            Made by Gaurav Gautam
          </footer>
        </div>
      </div>
    </div>
  );
}

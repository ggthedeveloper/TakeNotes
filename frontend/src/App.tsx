import { lazy, Suspense } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from '@/components/common/ProtectedRoute';
import { CreateNotesPage } from '@/pages/CreateNotesPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { LandingPage } from '@/pages/LandingPage';
import { LoginPage } from '@/pages/LoginPage';
import { OnboardingPage } from '@/pages/OnboardingPage';
import { RegisterPage } from '@/pages/RegisterPage';
import { SourceWorkspacePage } from '@/pages/SourceWorkspacePage';
import { WelcomePage } from '@/pages/WelcomePage';
import { createQueryClient } from '@/services/queryClient';

const DemoShowcasePage = lazy(() =>
  import('@/pages/DemoShowcasePage').then((m) => ({ default: m.DemoShowcasePage })),
);
const DocumentStudioPage = lazy(() =>
  import('@/pages/DocumentStudioPage').then((m) => ({ default: m.DocumentStudioPage })),
);
const InsightsPage = lazy(() =>
  import('@/pages/InsightsPage').then((m) => ({ default: m.InsightsPage })),
);
const LibraryAssistantPage = lazy(() =>
  import('@/pages/LibraryAssistantPage').then((m) => ({ default: m.LibraryAssistantPage })),
);
const MyHandwritingPage = lazy(() =>
  import('@/pages/MyHandwritingPage').then((m) => ({ default: m.MyHandwritingPage })),
);
const NotesStudioPage = lazy(() =>
  import('@/pages/NotesStudioPage').then((m) => ({ default: m.NotesStudioPage })),
);
const ProjectDetailPage = lazy(() =>
  import('@/pages/ProjectDetailPage').then((m) => ({ default: m.ProjectDetailPage })),
);
const RevisionWorkspacePage = lazy(() =>
  import('@/pages/RevisionWorkspacePage').then((m) => ({ default: m.RevisionWorkspacePage })),
);
const SettingsPage = lazy(() =>
  import('@/pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
);
const StudyWorkspacePage = lazy(() =>
  import('@/pages/StudyWorkspacePage').then((m) => ({ default: m.StudyWorkspacePage })),
);

function RouteFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-[50vh] items-center justify-center bg-slate-50 text-sm text-slate-600 dark:bg-slate-950 dark:text-slate-300"
    >
      Loading workspace...
    </div>
  );
}

const defaultQueryClient = createQueryClient();

export function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/welcome" element={<WelcomePage />} />
        <Route path="/demo" element={<DemoShowcasePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route
          path="/onboarding"
          element={
            <ProtectedRoute>
              <OnboardingPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <DashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/library"
          element={
            <ProtectedRoute>
              <LibraryAssistantPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/study"
          element={
            <ProtectedRoute>
              <StudyWorkspacePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/revision"
          element={
            <ProtectedRoute>
              <RevisionWorkspacePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/insights"
          element={
            <ProtectedRoute>
              <InsightsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/create"
          element={
            <ProtectedRoute>
              <CreateNotesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/projects/:projectId"
          element={
            <ProtectedRoute>
              <ProjectDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/sources/:sourceId"
          element={
            <ProtectedRoute>
              <SourceWorkspacePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/notes/:documentId"
          element={
            <ProtectedRoute>
              <NotesStudioPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/studio"
          element={
            <ProtectedRoute>
              <DocumentStudioPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/handwriting"
          element={
            <ProtectedRoute>
              <MyHandwritingPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/settings"
          element={
            <ProtectedRoute>
              <SettingsPage />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={defaultQueryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  );
}

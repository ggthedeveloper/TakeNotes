import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ProtectedRoute } from '@/components/common/ProtectedRoute';
import { CreateNotesPage } from '@/pages/CreateNotesPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { DemoShowcasePage } from '@/pages/DemoShowcasePage';
import { DocumentStudioPage } from '@/pages/DocumentStudioPage';
import { LandingPage } from '@/pages/LandingPage';
import { LoginPage } from '@/pages/LoginPage';
import { MyHandwritingPage } from '@/pages/MyHandwritingPage';
import { NotesStudioPage } from '@/pages/NotesStudioPage';
import { OnboardingPage } from '@/pages/OnboardingPage';
import { ProjectDetailPage } from '@/pages/ProjectDetailPage';
import { RegisterPage } from '@/pages/RegisterPage';
import { SettingsPage } from '@/pages/SettingsPage';
import { SourceWorkspacePage } from '@/pages/SourceWorkspacePage';
import { WelcomePage } from '@/pages/WelcomePage';
import { createQueryClient } from '@/services/queryClient';

const defaultQueryClient = createQueryClient();

export function AppRoutes() {
  return (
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

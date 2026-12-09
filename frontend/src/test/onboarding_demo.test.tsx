import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { createQueryClient } from '@/services/queryClient';
import { useAuthStore } from '@/stores/authStore';

function renderWithRouter(initialPath: string) {
  const queryClient = createQueryClient();
  queryClient.setDefaultOptions({
    queries: { retry: false },
    mutations: { retry: false },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('Phase 8.2 Welcome, Onboarding Wizard & Offline Demo UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().clearSession();
  });

  it('renders Welcome screen with capabilities and Get Started / Explore Demo actions', () => {
    renderWithRouter('/welcome');
    expect(screen.getByRole('heading', { name: /welcome to takenotes/i })).toBeInTheDocument();
    expect(
      screen.getByText(
        /transform lectures into structured study notes, personalized handwritten notes and beautiful documents/i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/youtube lecture and playlist workflows/i)).toBeInTheDocument();
    expect(screen.getByText(/personalized handwriting/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /get started/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /explore demo/i })).toBeInTheDocument();
  });

  it('completes the 4-step Onboarding Wizard without requiring an API key', async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession('jwt-onboard', {
      id: 'user-1',
      name: 'Ada Lovelace',
      email: 'ada@example.com',
      is_active: true,
      preferred_language: 'en',
      onboarding_status: 'not_started',
      onboarding_step: 0,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/auth/onboarding') && (!init?.method || init.method === 'GET')) {
        return new Response(
          JSON.stringify({
            status: 'not_started',
            current_step: 0,
            preferred_language: 'en',
            completed_at: null,
            has_projects: false,
            has_demo_project: false,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/auth/onboarding') && init?.method === 'PUT') {
        const body = JSON.parse(String(init.body));
        return new Response(
          JSON.stringify({
            status: body.status,
            current_step: body.current_step,
            preferred_language: body.preferred_language || 'en',
            completed_at: body.status === 'completed' ? new Date().toISOString() : null,
            has_projects: false,
            has_demo_project: false,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/providers')) {
        return new Response(
          JSON.stringify({
            default_provider: 'mock',
            default_model: 'mock-lecture-v1',
            has_live_ai_provider: false,
            providers: [
              {
                name: 'gemini',
                display_name: 'Google Gemini',
                capabilities: ['llm'],
                requires_api_key: true,
                env_var_name: 'GEMINI_API_KEY',
                is_implemented: true,
                is_configured: false,
                has_api_key: false,
                connection_tested: false,
                is_live_ai: false,
                default_model: 'gemini-2.5-flash',
                supported_models: ['gemini-2.5-flash'],
                notes: 'Gemini',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response(
        JSON.stringify({
          id: 'user-1',
          name: 'Ada Lovelace',
          email: 'ada@example.com',
          is_active: true,
          preferred_language: 'hinglish',
          onboarding_status: 'completed',
          onboarding_step: 4,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      );
    });

    renderWithRouter('/onboarding');
    expect(
      await screen.findByRole('heading', { name: /welcome to your local study studio/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /continue to ai provider status/i }));
    expect(
      await screen.findByRole('heading', { name: /ai provider configuration status/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/google gemini/i)).toBeInTheDocument();
    expect(screen.getByText(/not tested/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /continue to language/i }));
    expect(
      await screen.findByRole('heading', { name: /language preferences/i }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /hinglish/i }));
    await user.click(screen.getByRole('button', { name: /complete setup/i }));

    expect(await screen.findByRole('heading', { name: /setup complete/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /open dashboard/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /explore demo project/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /configure ai later/i })).toBeInTheDocument();
  });

  it('shows DEMO badge, provider guidance, and confirmed Reset Demo on Dashboard', async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession('jwt-dash', {
      id: 'user-1',
      name: 'Ada Lovelace',
      email: 'ada@example.com',
      is_active: true,
      onboarding_status: 'completed',
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    let resetCalled = false;
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/demo/reset') && init?.method === 'POST') {
        resetCalled = true;
        return new Response(
          JSON.stringify({ initialized: true, is_demo_fixture: true, lectures: [] }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/projects')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'demo-proj-1',
                user_id: 'user-1',
                title: 'Linear Algebra — Complete Lecture Series',
                description: 'DEMO course',
                status: 'ready',
                source_type: 'playlist',
                source_url: null,
                is_demo: true,
                demo_key: 'linear_algebra_complete_series',
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
              {
                id: 'real-proj-1',
                user_id: 'user-1',
                title: 'Signal Processing Notes',
                description: 'User project',
                status: 'draft',
                source_type: null,
                source_url: null,
                is_demo: false,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ],
            total: 2,
            limit: 20,
            offset: 0,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/providers')) {
        return new Response(
          JSON.stringify({
            default_provider: 'mock',
            default_model: 'mock-lecture-v1',
            has_live_ai_provider: false,
            providers: [],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response(
        JSON.stringify({
          id: 'user-1',
          name: 'Ada Lovelace',
          email: 'ada@example.com',
          is_active: true,
          onboarding_status: 'completed',
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      );
    });

    renderWithRouter('/dashboard');
    expect(
      await screen.findByText(/you're currently using local demo capabilities/i),
    ).toBeInTheDocument();
    expect(screen.getByText('DEMO')).toBeInTheDocument();
    expect(screen.getByText(/signal processing notes/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^reset demo$/i }));
    await user.click(screen.getByRole('button', { name: /confirm reset demo/i }));
    await waitFor(() => expect(resetCalled).toBe(true));
  });
});

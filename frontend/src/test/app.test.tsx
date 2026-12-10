import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { createQueryClient } from '@/services/queryClient';
import { useAuthStore } from '@/stores/authStore';
import { useThemeStore } from '@/stores/themeStore';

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

describe('TakeNotes Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().clearSession();
    useThemeStore.getState().setTheme('light');
  });

  it('renders the landing page with hero, features, and output formats', () => {
    renderWithRouter('/');
    expect(
      screen.getByRole('heading', { name: /turn video lectures into structured/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/built for serious coursework/i)).toBeInTheDocument();
    expect(screen.getByText(/output formats roadmap/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /create free account/i })).toBeInTheDocument();
  });

  it('redirects unauthenticated users from protected dashboard to login', async () => {
    renderWithRouter('/dashboard');
    expect(
      await screen.findByRole('heading', { name: /sign in to takenotes/i }),
    ).toBeInTheDocument();
  });

  it('validates login form inputs and shows error message on failed login', async () => {
    const user = userEvent.setup();
    renderWithRouter('/login');

    await user.click(screen.getByRole('button', { name: /^sign in$/i }));
    expect(await screen.findByText(/please enter a valid email address/i)).toBeInTheDocument();
    expect(screen.getByText(/password is required/i)).toBeInTheDocument();

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: { code: 'authentication_failed', message: 'Invalid email or password.' },
        }),
        { status: 401, headers: { 'Content-Type': 'application/json' } },
      ),
    );

    await user.type(screen.getByLabelText(/^email$/i), 'ada@example.com');
    await user.type(screen.getByLabelText(/^password$/i), 'WrongPassword');
    await user.click(screen.getByRole('button', { name: /^sign in$/i }));

    expect(await screen.findByText(/invalid email or password/i)).toBeInTheDocument();
  });

  it('validates registration form password matching and registers successfully', async () => {
    const user = userEvent.setup();
    renderWithRouter('/register');

    await user.type(screen.getByLabelText(/full name/i), 'Ada Lovelace');
    await user.type(screen.getByLabelText(/^email$/i), 'ada@example.com');
    await user.type(screen.getByLabelText(/^password$/i), 'StrongPass123!');
    await user.type(screen.getByLabelText(/confirm password/i), 'Mismatch123!');
    await user.click(screen.getByRole('button', { name: /create account/i }));

    expect(await screen.findByText(/passwords do not match/i)).toBeInTheDocument();

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/auth/register')) {
        return new Response(
          JSON.stringify({
            access_token: 'jwt-token-123',
            token_type: 'bearer',
            expires_in: 3600,
            user: {
              id: 'user-1',
              name: 'Ada Lovelace',
              email: 'ada@example.com',
              is_active: true,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/projects')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(
        JSON.stringify({
          default_provider: 'mock',
          default_model: 'mock-lecture-v1',
          providers: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      );
    });

    await user.clear(screen.getByLabelText(/confirm password/i));
    await user.type(screen.getByLabelText(/confirm password/i), 'StrongPass123!');
    await user.click(screen.getByRole('button', { name: /create account/i }));

    expect(await screen.findByText(/welcome back, ada lovelace/i)).toBeInTheDocument();
  });

  it('shows loading, error, and empty states on the dashboard', async () => {
    useAuthStore.getState().setSession('fake-token', {
      id: 'user-1',
      name: 'Ada Lovelace',
      email: 'ada@example.com',
      is_active: true,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    // Test loading + empty state
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/projects')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/providers')) {
        return new Response(
          JSON.stringify({
            default_provider: 'mock',
            default_model: 'mock-lecture-v1',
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
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      );
    });

    renderWithRouter('/dashboard');
    expect(screen.getByText(/loading your projects/i)).toBeInTheDocument();
    expect(await screen.findByText(/no lecture projects yet/i)).toBeInTheDocument();

    // Test error state on fresh render
    vi.restoreAllMocks();
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/projects')) {
        return new Response(
          JSON.stringify({ error: { code: 'server_error', message: 'Backend unavailable' } }),
          { status: 500, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response(
        JSON.stringify({
          default_provider: 'mock',
          default_model: 'mock-lecture-v1',
          providers: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      );
    });

    renderWithRouter('/dashboard');
    await waitFor(() => {
      expect(screen.getByText(/backend unavailable/i)).toBeInTheDocument();
    });
  });

  it('toggles light and dark themes and renders Phase 2 ingestion page', async () => {
    const user = userEvent.setup();
    useAuthStore.getState().setSession('fake-token', {
      id: 'user-1',
      name: 'Ada Lovelace',
      email: 'ada@example.com',
      is_active: true,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/projects') || url.includes('/sources')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(
        JSON.stringify({
          id: 'user-1',
          name: 'Ada Lovelace',
          email: 'ada@example.com',
          is_active: true,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      );
    });

    renderWithRouter('/create');
    expect(screen.getByRole('heading', { name: /add lecture source/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /manual transcript/i })).toBeInTheDocument();

    const themeButtons = screen.getAllByRole('button', { name: /switch to dark theme/i });
    await user.click(themeButtons[0]);
    expect(document.documentElement.classList.contains('dark')).toBe(true);
  });
});

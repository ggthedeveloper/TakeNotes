import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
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

describe('Phase 8.3 Settings -> AI Providers Manager UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setSession('jwt-p83', {
      id: 'user-1',
      name: 'Ada Lovelace',
      email: 'ada@example.com',
      is_active: true,
      preferred_language: 'en',
      onboarding_status: 'completed',
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });
  });

  it('saves, masks, confirms connection tests, and removes credentials safely', async () => {
    const user = userEvent.setup();
    let openaiHasKey = false;
    let testCalls = 0;

    const buildProvidersPayload = () => ({
      default_provider: 'mock',
      default_model: 'mock-lecture-v1',
      active_provider: 'mock',
      active_model: 'mock-lecture-v1',
      has_live_ai_provider: openaiHasKey,
      keychain_available: true,
      keychain_message: null,
      providers: [
        {
          name: 'mock',
          display_name: 'Mock Provider (Development & Testing)',
          capabilities: ['llm', 'embedding', 'transcription', 'vision'],
          requires_api_key: false,
          env_var_name: null,
          is_implemented: true,
          is_configured: true,
          has_api_key: false,
          connection_tested: false,
          is_live_ai: false,
          is_active_for_user: true,
          default_model: 'mock-lecture-v1',
          selected_model: 'mock-lecture-v1',
          supported_models: ['mock-lecture-v1'],
          supports_manual_model: false,
          credential_source: 'not_required',
          last_test_status: 'not_tested',
          last_test_message: null,
          last_tested_at: null,
          notes: 'Offline deterministic demo/mock adapter.',
        },
        {
          name: 'openai',
          display_name: 'OpenAI',
          capabilities: ['llm', 'embedding', 'transcription', 'vision'],
          requires_api_key: true,
          env_var_name: 'OPENAI_API_KEY',
          is_implemented: true,
          is_configured: openaiHasKey,
          has_api_key: openaiHasKey,
          connection_tested: testCalls > 0,
          is_live_ai: openaiHasKey,
          is_active_for_user: false,
          default_model: 'gpt-4.1-mini',
          selected_model: 'gpt-4.1-mini',
          supported_models: ['gpt-4.1-mini', 'gpt-4.1'],
          supports_manual_model: false,
          credential_source: openaiHasKey ? 'keychain' : 'none',
          last_test_status: testCalls > 0 ? 'passed' : 'not_tested',
          last_test_message: testCalls > 0 ? 'Verified OpenAI connectivity.' : null,
          last_tested_at: null,
          cost_warning: 'External OpenAI API calls are billed per token.',
          notes: 'Supports strict JSON schema structured generation.',
        },
        {
          name: 'ollama',
          display_name: 'Ollama (Local Models)',
          capabilities: ['llm', 'embedding', 'vision'],
          requires_api_key: false,
          env_var_name: null,
          is_implemented: true,
          is_configured: true,
          has_api_key: false,
          connection_tested: false,
          is_live_ai: false,
          is_active_for_user: false,
          default_model: 'llama3.2',
          selected_model: 'llama3.2',
          supported_models: ['llama3.2', 'qwen2.5'],
          supports_manual_model: true,
          credential_source: 'not_required',
          last_test_status: 'not_tested',
          ollama_base_url: 'http://localhost:11434',
          allow_remote_url: false,
          notes: 'Connects to already-running Ollama server.',
        },
      ],
    });

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = init?.method || 'GET';

      if (url.includes('/providers/openai/test') && method === 'POST') {
        const body = JSON.parse(String(init?.body));
        expect(body.confirm_external_request).toBe(true);
        testCalls += 1;
        return new Response(
          JSON.stringify({
            provider: 'openai',
            model: 'gpt-4.1-mini',
            status: 'passed',
            tested_at: new Date().toISOString(),
            message: 'Verified OpenAI connectivity.',
            is_external_request: true,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/providers/openai/credential') && method === 'DELETE') {
        openaiHasKey = false;
        return new Response(JSON.stringify(buildProvidersPayload()), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/providers/openai') && method === 'PUT') {
        openaiHasKey = true;
        return new Response(JSON.stringify(buildProvidersPayload()), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/providers')) {
        return new Response(JSON.stringify(buildProvidersPayload()), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/auth/onboarding')) {
        return new Response(
          JSON.stringify({
            status: 'completed',
            current_step: 4,
            preferred_language: 'en',
            completed_at: new Date().toISOString(),
            has_projects: false,
            has_demo_project: false,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/demo')) {
        return new Response(
          JSON.stringify({ initialized: false, is_demo_fixture: true, lectures: [] }),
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

    renderWithRouter('/settings');

    const openaiCard = await screen.findByTestId('provider-card-openai');
    expect(within(openaiCard).getByText(/no api key stored/i)).toBeInTheDocument();

    const keyInput = within(openaiCard).getByLabelText(/enter api key/i) as HTMLInputElement;
    await user.type(keyInput, 'sk-fake-never-persist-in-ui');
    await user.click(within(openaiCard).getByRole('button', { name: /save key/i }));

    await waitFor(() =>
      expect(within(openaiCard).getByText(/api key configured \(keychain\)/i)).toBeInTheDocument(),
    );
    // Password field cleared and raw secret never displayed
    expect(keyInput.value).toBe('');
    expect(document.body.textContent).not.toContain('sk-fake-never-persist-in-ui');
    expect(testCalls).toBe(0);

    // Clicking Test Connection requires explicit confirmation before firing POST /test
    await user.click(within(openaiCard).getByRole('button', { name: /test connection/i }));
    expect(within(openaiCard).getByText(/confirm external connection test/i)).toBeInTheDocument();
    expect(testCalls).toBe(0);

    await user.click(
      within(openaiCard).getByRole('button', { name: /confirm & test connection/i }),
    );
    await waitFor(() => expect(testCalls).toBe(1));

    // Remove credential
    await user.click(within(openaiCard).getByRole('button', { name: /remove key/i }));
    await waitFor(() =>
      expect(within(openaiCard).getByText(/no api key stored/i)).toBeInTheDocument(),
    );
  });
});

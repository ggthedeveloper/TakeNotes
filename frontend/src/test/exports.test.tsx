import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { createQueryClient } from '@/services/queryClient';
import { useAuthStore } from '@/stores/authStore';

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function renderRoute(path: string) {
  const queryClient = createQueryClient();
  queryClient.setDefaultOptions({
    queries: { retry: false },
    mutations: { retry: false },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const mockUser = {
  id: 'user-1',
  name: 'Ada Lovelace',
  email: 'ada@example.com',
  is_active: true,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

const sampleDoc = {
  id: 'doc-1',
  user_id: 'user-1',
  lecture_id: 'lec-1',
  source_id: null,
  analysis_id: 'an-1',
  title: 'Quantum Mechanics Lecture 1',
  generation_mode: 'detailed',
  language: 'en',
  status: 'completed',
  document_content: {
    title: 'Quantum Mechanics Lecture 1',
    subtitle: 'Wave-Particle Duality',
    generation_mode: 'detailed',
    language: 'en',
    scope: 'lecture',
    overview: 'Introductory wave equations.',
    learning_objectives: ['Understand wavefunctions'],
    table_of_contents: [],
    sections: [
      {
        section_id: 'sec-1',
        title: 'Schrodinger Equation',
        sequence_number: 1,
        lecture_id: null,
        lecture_title: null,
        topic_id: null,
        summary: 'Time-dependent formulation.',
        start_time: 0,
        end_time: 120,
        covered_concept_ids: [],
        covered_definition_ids: [],
        covered_example_ids: [],
        covered_equation_ids: [],
        blocks: [],
        subsections: [],
        source_references: [],
      },
    ],
    formula_sheet: [],
    glossary: [],
    exam_checklist: [],
    quick_revision_summary: [],
    provider: 'mock',
    model: 'mock-1',
    coverage_report: {
      total_concepts: 1,
      covered_concepts: 1,
      total_definitions: 0,
      covered_definitions: 0,
      total_examples: 0,
      covered_examples: 0,
      total_equations: 0,
      covered_equations: 0,
      coverage_score: 1,
      missing_concept_titles: [],
      missing_definition_terms: [],
      missing_example_titles: [],
      missing_equation_descriptions: [],
      invalid_reference_count: 0,
      duplicate_block_count: 0,
      unverified_math_count: 0,
      warnings: [],
    },
  },
  coverage_report: null,
  version: 1,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

describe('TakeNotes Phase 6 Document Studio UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setSession('fake-jwt', mockUser);
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn(() => 'blob:mock-download'),
      revokeObjectURL: vi.fn(),
    });
  });

  it('supports format selection, live preview, export creation, download, and deletion in /studio', async () => {
    const user = userEvent.setup();
    let exportsData: Array<Record<string, unknown>> = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/api/v1/notes?limit=') && method === 'GET') {
        return jsonResponse({ items: [sampleDoc], total: 1, limit: 50, offset: 0 });
      }
      if (url.endsWith('/handwriting/fonts')) {
        return jsonResponse([
          {
            font_id: 'neat_student',
            font_name: 'Neat Student',
            font_category: 'neat',
            license_name: 'OFL',
            attribution: 'Test',
            supported_languages: ['en'],
            supported_glyphs: 500,
            supports_devanagari: false,
            supports_math_symbols: true,
            preview_image: '/api/v1/handwriting/fonts/neat_student/preview',
            is_active: true,
          },
        ]);
      }
      if (url.endsWith('/handwriting/profiles')) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.includes('/api/v1/exports/preview') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}'));
        return jsonResponse({
          format: body.format,
          mime_type: body.format === 'markdown' ? 'text/markdown' : 'image/png',
          content_text:
            body.format === 'markdown' ? '# Quantum Mechanics Lecture 1\n\nPreview body' : null,
          preview_base64: body.format === 'pdf' ? 'ZmFrZV9wbmc=' : null,
          page_count: 2,
          warnings: [],
        });
      }
      if (url.endsWith('/api/v1/exports') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}'));
        const created = {
          id: 'exp-1',
          user_id: 'user-1',
          document_id: body.document_id,
          format: body.format,
          configuration: body,
          status: 'completed',
          progress: 100,
          execution_mode: 'in_process_fallback',
          file_name: `quantum_notes.${body.format === 'markdown' ? 'md' : 'pdf'}`,
          mime_type: body.format === 'markdown' ? 'text/markdown' : 'application/pdf',
          file_size: 4096,
          checksum: 'abc123',
          page_count: 2,
          validation_report: { valid: true },
          error_message: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          completed_at: new Date().toISOString(),
          expires_at: new Date(Date.now() + 3600_000).toISOString(),
        };
        exportsData = [created];
        return jsonResponse(created, 202);
      }
      if (url.includes('/api/v1/exports?') && method === 'GET') {
        return jsonResponse({
          items: exportsData,
          total: exportsData.length,
          limit: 30,
          offset: 0,
        });
      }
      if (url.endsWith('/api/v1/exports/exp-1/download') && method === 'GET') {
        return new Response(new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' }), {
          status: 200,
          headers: { 'Content-Disposition': 'attachment; filename="quantum_notes.md"' },
        });
      }
      if (url.endsWith('/api/v1/exports/exp-1') && method === 'DELETE') {
        exportsData = [];
        return new Response(null, { status: 204 });
      }
      return jsonResponse({ detail: `Unhandled ${method} ${url}` }, 404);
    });
    vi.stubGlobal('fetch', fetchMock);

    renderRoute('/studio');

    await waitFor(() => {
      expect(screen.getByText('Document Studio & Multi-Format Export')).toBeInTheDocument();
    });

    // Switch to Markdown format and trigger Preview Output
    await user.click(screen.getByRole('button', { name: /Markdown \(\.md\)/i }));
    await user.click(screen.getByRole('button', { name: /Preview Output/i }));

    await waitFor(() => {
      expect(screen.getByText(/# Quantum Mechanics Lecture 1/i)).toBeInTheDocument();
    });

    // Generate Export and check Export History + Download + Delete
    await user.click(screen.getByRole('button', { name: /Generate Export/i }));

    await waitFor(() => {
      expect(screen.getByText('quantum_notes.md')).toBeInTheDocument();
    });

    const downloadBtn = screen.getByRole('button', { name: /Download/i });
    expect(downloadBtn).toBeEnabled();
    await user.click(downloadBtn);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining('/api/v1/exports/exp-1/download'),
        expect.any(Object),
      );
    });

    await user.click(screen.getByRole('button', { name: /Delete export quantum_notes.md/i }));
    await waitFor(() => {
      expect(screen.queryByText('quantum_notes.md')).not.toBeInTheDocument();
    });
  });
});

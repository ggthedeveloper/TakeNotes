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

describe('TakeNotes Phase 5 My Handwriting & Handwritten Studio UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setSession('fake-jwt', mockUser);
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn(() => 'blob:mock-url'),
      revokeObjectURL: vi.fn(),
    });
  });

  it('supports MyHandwritingPage profile creation, sample upload, glyph verification, font compile, preview, and approval', async () => {
    const user = userEvent.setup();
    const profiles: Array<Record<string, unknown>> = [];
    let glyphs: Array<Record<string, unknown>> = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.endsWith('/handwriting/fonts')) {
        return jsonResponse([
          {
            font_id: 'neat_student',
            font_name: 'Neat Student (Patrick Hand)',
            font_category: 'neat',
            license_name: 'SIL Open Font License 1.1',
            attribution: 'Patrick Wagesreiter',
            supported_languages: ['en'],
            supported_glyphs: 728,
            supports_devanagari: false,
            supports_math_symbols: true,
            preview_image: '/api/v1/handwriting/fonts/neat_student/preview',
            is_active: true,
          },
        ]);
      }
      if (url.includes('/preview') && method === 'GET') {
        return new Response(new Blob(['png'], { type: 'image/png' }), { status: 200 });
      }
      if (url.includes('/glyphs/') && url.endsWith('/image')) {
        return new Response(new Blob(['png'], { type: 'image/png' }), { status: 200 });
      }
      if (url.endsWith('/handwriting/profiles') && method === 'GET') {
        return jsonResponse({ items: profiles, total: profiles.length, limit: 50, offset: 0 });
      }
      if (url.endsWith('/handwriting/profiles') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}'));
        const created = {
          id: 'prof-1',
          user_id: 'user-1',
          profile_name: body.profile_name,
          language: body.language,
          generation_status: 'draft',
          glyph_coverage: { coverage_ratio: 0 },
          current_version: 0,
          is_approved: false,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        profiles.push(created);
        return jsonResponse(created, 201);
      }
      if (url.includes('/profiles/prof-1/samples') && method === 'POST') {
        glyphs = [
          {
            id: 'g-1',
            profile_id: 'prof-1',
            character: 'A',
            variant_index: 1,
            bbox: {},
            confidence: 0.92,
            is_verified: false,
            created_at: new Date().toISOString(),
          },
        ];
        profiles[0] = {
          ...profiles[0],
          generation_status: 'review_pending',
          glyph_coverage: { coverage_ratio: 0.95 },
        };
        return jsonResponse({
          profile: profiles[0],
          glyphs,
          sample_quality_score: 0.91,
          sharpness_score: 120.5,
          missing_characters: [],
          warnings: [],
        });
      }
      if (url.includes('/profiles/prof-1/glyphs')) {
        return jsonResponse(glyphs);
      }
      if (url.includes('/glyphs/g-1') && method === 'PATCH') {
        glyphs[0] = { ...glyphs[0], character: 'A', is_verified: true };
        return jsonResponse(glyphs[0]);
      }
      if (url.includes('/profiles/prof-1/generate-font') && method === 'POST') {
        profiles[0] = {
          ...profiles[0],
          generation_status: 'completed',
          current_version: 1,
        };
        return jsonResponse(
          {
            profile: profiles[0],
            job: {
              id: 'hw-job-1',
              user_id: 'user-1',
              profile_id: 'prof-1',
              document_id: null,
              render_id: null,
              job_type: 'font_generation',
              status: 'completed',
              progress: 100,
              execution_mode: 'in_process_fallback',
              error_code: null,
              error_message: null,
              result_metadata: {},
              completed_at: new Date().toISOString(),
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          },
          202,
        );
      }
      if (url.includes('/handwriting/jobs/hw-job-1')) {
        return jsonResponse({
          id: 'hw-job-1',
          status: 'completed',
          progress: 100,
        });
      }
      if (url.includes('/profiles/prof-1/versions')) {
        return jsonResponse([
          {
            id: 'ver-1',
            profile_id: 'prof-1',
            version_number: 1,
            glyph_coverage: { coverage_ratio: 0.95 },
            created_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes('/profiles/prof-1/preview') && method === 'POST') {
        return jsonResponse({
          preview_base64:
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
          missing_characters: ['क'],
          coverage_ratio: 0.95,
          warnings: ['1 character(s) missing from personal font used script fallback.'],
        });
      }
      if (url.endsWith('/profiles/prof-1') && method === 'PATCH') {
        profiles[0] = { ...profiles[0], is_approved: true };
        return jsonResponse(profiles[0]);
      }
      return jsonResponse({});
    });
    vi.stubGlobal('fetch', fetchMock);

    renderRoute('/handwriting');

    expect(await screen.findByText('Neat Student (Patrick Hand)')).toBeInTheDocument();
    expect(screen.getByText('SIL Open Font License 1.1')).toBeInTheDocument();

    await user.type(screen.getByLabelText('Profile Name'), 'Ada Handwriting');
    await user.click(screen.getByRole('button', { name: /Create Profile/i }));

    expect(await screen.findByText('Studio: Ada Handwriting')).toBeInTheDocument();

    const fileInput = screen.getByLabelText('Upload handwriting sample files');
    const mockFile = new File(['png-bytes'], 'sample.png', { type: 'image/png' });
    await user.upload(fileInput, mockFile);
    await user.click(screen.getByRole('button', { name: /Extract & Segment Characters/i }));

    const verifyBtn = await screen.findByRole('button', { name: /Verify glyph A/i });
    await user.click(verifyBtn);

    await user.click(screen.getByRole('button', { name: /Compile Personal TTF Font/i }));

    const previewBtn = await screen.findByRole('button', { name: /Render Sample Text/i });
    await user.click(previewBtn);

    expect(await screen.findByText('Missing Glyph Notice')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Approve & Save Font/i }));

    await waitFor(() => {
      expect(screen.getAllByText('Approved').length).toBeGreaterThanOrEqual(1);
    });
  });

  it('supports NotesStudioPage Handwritten View customization and multi-page preview', async () => {
    const user = userEvent.setup();
    const renders: Array<Record<string, unknown>> = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.endsWith('/notes/doc-1') && method === 'GET') {
        return jsonResponse({
          id: 'doc-1',
          user_id: 'user-1',
          lecture_id: 'lec-1',
          source_id: 'src-1',
          analysis_id: 'an-1',
          title: 'Limits & Continuity Notes',
          generation_mode: 'detailed',
          language: 'en',
          status: 'completed',
          version: 1,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          coverage_report: {
            total_concepts: 1,
            covered_concepts: 1,
            total_definitions: 0,
            covered_definitions: 0,
            total_examples: 0,
            covered_examples: 0,
            total_equations: 0,
            covered_equations: 0,
            coverage_score: 1.0,
            missing_concept_titles: [],
            missing_definition_terms: [],
            missing_example_titles: [],
            missing_equation_descriptions: [],
            invalid_reference_count: 0,
            duplicate_block_count: 0,
            unverified_math_count: 0,
            warnings: [],
          },
          document_content: {
            document_id: 'doc-1',
            title: 'Limits & Continuity Notes',
            subtitle: 'Calculus',
            generation_mode: 'detailed',
            language: 'en',
            scope: 'lecture',
            overview: 'Limits overview.',
            learning_objectives: [],
            table_of_contents: [],
            sections: [],
            formula_sheet: [],
            glossary: [],
            exam_checklist: [],
            quick_revision_summary: [],
            provider: 'mock',
            model: 'mock-v1',
            coverage_report: { coverage_score: 1.0 },
          },
        });
      }
      if (url.endsWith('/versions')) return jsonResponse([]);
      if (url.endsWith('/coverage')) return jsonResponse({ coverage_score: 1.0 });
      if (url.endsWith('/handwriting/fonts')) {
        return jsonResponse([
          {
            font_id: 'neat_student',
            font_name: 'Neat Student (Patrick Hand)',
            font_category: 'neat',
            license_name: 'SIL OFL 1.1',
            attribution: 'Patrick Wagesreiter',
            supported_languages: ['en'],
            supported_glyphs: 728,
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
      if (url.endsWith('/handwriting/notes/doc-1/renders')) {
        return jsonResponse(renders);
      }
      if (url.endsWith('/handwriting/notes/doc-1/render') && method === 'POST') {
        const rendered = {
          id: 'ren-1',
          user_id: 'user-1',
          document_id: 'doc-1',
          profile_id: null,
          font_id: 'neat_student',
          status: 'completed',
          page_count: 2,
          render_config: {},
          fallback_report: {
            fallback_glyph_events: 0,
            math_expressions_rendered: 1,
            diagrams_rendered: 1,
          },
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        renders.splice(0, renders.length, rendered);
        return jsonResponse(
          {
            render: rendered,
            job: { id: 'hw-rjob-1', status: 'completed', progress: 100, render_id: 'ren-1' },
          },
          202,
        );
      }
      if (url.includes('/handwriting/jobs/hw-rjob-1')) {
        return jsonResponse({
          id: 'hw-rjob-1',
          status: 'completed',
          progress: 100,
          render_id: 'ren-1',
        });
      }
      if (url.includes('/handwriting/renders/ren-1/pages/')) {
        return new Response(new Blob(['png'], { type: 'image/png' }), { status: 200 });
      }
      return jsonResponse({});
    });
    vi.stubGlobal('fetch', fetchMock);

    renderRoute('/notes/doc-1');

    const hwTab = await screen.findByRole('button', { name: /Handwritten View/i });
    await user.click(hwTab);

    await user.selectOptions(screen.getByLabelText('Notebook Paper'), 'grid');
    await user.click(screen.getByRole('button', { name: /Render Handwritten Notes/i }));

    expect(await screen.findByText(/Page 1 of 2/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Download PDF/i })).toBeInTheDocument();
  });
});

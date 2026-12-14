import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { createQueryClient } from '@/services/queryClient';
import { useAuthStore } from '@/stores/authStore';

const DEMO_USER = {
  id: 'demo-user-84',
  name: 'Demo Learner',
  email: 'demo.p84@demo.example.com',
  is_active: true,
  preferred_language: 'en' as const,
  onboarding_status: 'completed' as const,
  onboarding_step: 4,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

const DEMO_WORKSPACE = {
  initialized: true,
  is_demo_fixture: true,
  disclaimer:
    'Offline Demo Mode uses deterministic local fixtures. Sample lectures, analyses, and notes were not processed by a live external AI model.',
  project: {
    id: 'demo-proj-84',
    user_id: 'demo-user-84',
    title: 'Linear Algebra — Complete Lecture Series',
    description: 'DEMO offline course',
    status: 'ready',
    source_type: 'playlist',
    source_url: null,
    is_demo: true,
    demo_key: 'linear_algebra_complete_series',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  },
  source_id: 'src-84',
  playlist_analysis_id: 'plan-84',
  combined_notes_document_id: 'doc-combined-84',
  lectures: [
    {
      id: 'lec-1-84',
      title: 'Lecture 1: Vector Spaces, Subspaces, Linear Independence & Basis',
      playlist_position: 1,
      duration_seconds: 2200,
      analysis_id: 'an-1-84',
      notes_document_id: 'doc-1-84',
    },
    {
      id: 'lec-2-84',
      title:
        'Lecture 2: Eigenvalues, Eigenvectors, Characteristic Equation & Matrix Transformations',
      playlist_position: 2,
      duration_seconds: 2760,
      analysis_id: 'an-2-84',
      notes_document_id: 'doc-2-84',
    },
  ],
  seeded_at: new Date().toISOString(),
};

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

describe('Phase 8.4 Interactive Demo & Product Showcase UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    useAuthStore.getState().clearSession();
  });

  it('runs guest Start Interactive Walkthrough, skips & resumes, compares notes, previews handwriting & downloads export', async () => {
    const user = userEvent.setup();
    let exportCreated = false;
    let exportDownloaded = false;

    const origCreateObjectUrl = URL.createObjectURL;
    const origRevokeObjectUrl = URL.revokeObjectURL;
    const createObjectUrlSpy = vi.fn().mockReturnValue('blob:http://localhost/demo-export');
    const revokeObjectUrlSpy = vi.fn();
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: createObjectUrlSpy,
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: revokeObjectUrlSpy,
    });

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();

      if (url.includes('/demo/session') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            access_token: 'guest-demo-jwt',
            token_type: 'bearer',
            expires_in: 3600,
            user: DEMO_USER,
            demo: DEMO_WORKSPACE,
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.endsWith('/api/v1/demo') || url.endsWith('/demo')) {
        return new Response(JSON.stringify(DEMO_WORKSPACE), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      if (url.includes('/transcript')) {
        return new Response(
          JSON.stringify({
            id: 'tr-1',
            lecture_id: 'lec-1-84',
            language: 'en',
            original_language: 'en',
            source_method: 'demo_fixture',
            full_text: 'Vector space axioms and subspaces.',
            status: 'completed',
            failure_reason: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            segments: [
              {
                id: 'seg-1',
                sequence_number: 1,
                start_time: 0,
                end_time: 45,
                text: 'Welcome to Lecture 1 on vector spaces and linear independence.',
              },
              {
                id: 'seg-2',
                sequence_number: 2,
                start_time: 45,
                end_time: 105,
                text: 'A subset W is a subspace if 0 is in W and closure holds.',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/lectures/') && url.endsWith('/analysis')) {
        return new Response(
          JSON.stringify({
            id: 'an-1-84',
            lecture_id: 'lec-1-84',
            user_id: DEMO_USER.id,
            provider: 'demo_fixture',
            model: 'deterministic-offline-v1',
            output_language: 'en',
            analysis_depth: 'standard',
            analysis_version: 1,
            status: 'completed',
            config_metadata: { is_demo_fixture: true },
            structured_output: {
              lecture_id: 'lec-1-84',
              lecture_title: DEMO_WORKSPACE.lectures[0].title,
              detected_language: 'en',
              output_language: 'en',
              subject: 'Linear Algebra',
              main_topic: 'Vector Spaces & Subspaces',
              overview: 'Offline fixture overview',
              learning_objectives: ['Verify the three subspace criteria'],
              topic_sequence: [
                {
                  topic_id: 'top-1',
                  title: 'Subspace Criteria',
                  description: 'Three tests for a subspace.',
                  subtopics: ['Zero vector'],
                  sequence_number: 1,
                  start_time: 45,
                  end_time: 105,
                  concept_ids: ['c-1'],
                  source_references: [
                    {
                      transcript_segment_ids: ['seg-2'],
                      start_time: 45,
                      end_time: 105,
                      source_text: 'A subset W is a subspace',
                    },
                  ],
                },
              ],
              teaching_sequence: [],
              concepts: [
                {
                  concept_id: 'c-1',
                  title: 'Subspace',
                  definition: 'Subset closed under vector addition and scalar multiplication.',
                  detailed_explanation: 'Must contain 0.',
                  importance: 'high',
                  sequence_number: 1,
                  prerequisites: [],
                  related_concepts: [],
                  evidence_origin: 'transcript_supported',
                  source_references: [
                    {
                      transcript_segment_ids: ['seg-2'],
                      start_time: 45,
                      end_time: 105,
                      source_text: 'A subset W is a subspace',
                    },
                  ],
                },
              ],
              definitions: [],
              examples: [],
              equations: [
                {
                  equation_id: 'eq-1',
                  description: 'Linear Combination Null Condition',
                  latex_expression: 'c_1 v_1 + c_2 v_2 = 0',
                  variables: {},
                  units: {},
                  derivation_steps: [],
                  numerical_substitutions: [],
                  final_result: null,
                  is_uncertain: false,
                  uncertainty_note: null,
                  sequence_number: 1,
                  evidence_origin: 'transcript_supported',
                  source_references: [
                    {
                      transcript_segment_ids: ['seg-1'],
                      start_time: 0,
                      end_time: 45,
                      source_text: 'Vector spaces',
                    },
                  ],
                },
              ],
              comparisons: [],
              important_points: [],
              conclusion: 'Basis gives dimension.',
              source_coverage: 1,
              quality_report: {
                transcript_coverage: 1,
                covered_segment_count: 2,
                total_segment_count: 2,
                unsupported_claims: [],
                missing_sections: [],
                uncertain_extractions: [],
                invalid_reference_count: 0,
                schema_validation_status: 'valid',
              },
            },
            token_usage: {},
            error_code: null,
            error_message: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            completed_at: new Date().toISOString(),
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/sources/') && url.endsWith('/analysis')) {
        return new Response(
          JSON.stringify({
            id: 'plan-84',
            source_id: 'src-84',
            user_id: DEMO_USER.id,
            provider: 'demo_fixture',
            model: 'deterministic-offline-v1',
            output_language: 'en',
            analysis_version: 1,
            status: 'completed',
            structured_output: {
              source_id: 'src-84',
              playlist_title: 'Linear Algebra',
              output_language: 'en',
              subject_overview: 'Connects subspaces to eigenspaces.',
              lecture_summaries: [],
              combined_topic_sequence: [],
              repeated_concepts: [
                {
                  concept_title: 'Subspace',
                  lecture_ids: ['lec-1-84', 'lec-2-84'],
                  lecture_titles: ['Lecture 1', 'Lecture 2'],
                  occurrence_count: 2,
                },
              ],
              cross_lecture_relationships: [],
              prerequisite_graph: [],
            },
            token_usage: {},
            error_code: null,
            error_message: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            completed_at: new Date().toISOString(),
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.endsWith('/handwriting/fonts')) {
        return new Response(
          JSON.stringify([
            {
              font_id: 'neat_student',
              font_name: 'Neat Student',
              font_category: 'print',
              license_name: 'SIL OFL',
              attribution: 'Bundled',
              supported_languages: ['en'],
              supported_glyphs: 'A-Z',
              supports_devanagari: false,
              supports_math_symbols: true,
              preview_image: null,
              is_active: true,
            },
          ]),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/handwriting/fonts/neat_student/preview')) {
        return new Response(new Blob(['png'], { type: 'image/png' }), { status: 200 });
      }

      if (url.includes('/handwriting/profiles')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      if (url.includes('/renders')) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      if (url.includes('/notes/')) {
        return new Response(
          JSON.stringify({
            id: 'doc-1-84',
            user_id: DEMO_USER.id,
            lecture_id: 'lec-1-84',
            source_id: 'src-84',
            analysis_id: 'an-1-84',
            title: DEMO_WORKSPACE.lectures[0].title,
            generation_mode: 'detailed',
            language: 'en',
            status: 'completed',
            version: 1,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            coverage_report: null,
            document_content: {
              document_id: 'doc-1-84',
              scope: 'lecture',
              lecture_id: 'lec-1-84',
              source_id: 'src-84',
              analysis_id: 'an-1-84',
              title: DEMO_WORKSPACE.lectures[0].title,
              subject: 'Linear Algebra',
              generation_mode: 'detailed',
              language: 'en',
              overview: 'Detailed demo notes on vector spaces.',
              learning_objectives: ['Check subspace axioms'],
              table_of_contents: [],
              sections: [
                {
                  section_id: 'sec-1',
                  sequence_number: 1,
                  title: 'Subspace Verification',
                  summary: 'Three criteria',
                  subsections: [],
                  blocks: [
                    {
                      block_id: 'b-1',
                      block_type: 'definition',
                      title: 'Subspace',
                      text: 'Subset containing 0 closed under addition and scaling.',
                      latex_expression: null,
                      steps: [],
                      final_result: null,
                      diagram_mermaid: null,
                      diagram_nodes: [],
                      diagram_edges: [],
                      answer: null,
                      source_references: [
                        {
                          transcript_segment_ids: ['seg-2'],
                          start_time: 45,
                          end_time: 105,
                          source_text: 'A subset W is a subspace',
                        },
                      ],
                      evidence_origin: 'transcript_supported',
                      verification_status: 'verified',
                      verification_note: null,
                    },
                  ],
                },
              ],
              formula_sheet: [],
              diagrams: [],
              glossary: [],
              exam_checklist: [],
              quick_revision_summary: ['Zero vector must be inside W.'],
              provider: 'demo_fixture',
              model: 'deterministic-offline-v1',
              coverage_report: {
                total_concepts: 1,
                covered_concepts: 1,
                total_definitions: 1,
                covered_definitions: 1,
                total_examples: 0,
                covered_examples: 0,
                total_equations: 1,
                covered_equations: 1,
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
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/exports/preview') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            format: 'markdown',
            mime_type: 'text/markdown',
            content_text: '# Linear Algebra Demo Notes',
            preview_base64: null,
            page_count: 1,
            warnings: [],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.endsWith('/exports') && init?.method === 'POST') {
        exportCreated = true;
        return new Response(
          JSON.stringify({
            id: 'exp-84',
            user_id: DEMO_USER.id,
            document_id: 'doc-1-84',
            format: 'markdown',
            configuration: {},
            status: 'completed',
            progress: 100,
            execution_mode: 'inline',
            file_name: 'linear_algebra_demo.md',
            mime_type: 'text/markdown',
            file_size: 2048,
            checksum: 'abc',
            page_count: 1,
            validation_report: {},
            error_message: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            completed_at: new Date().toISOString(),
            expires_at: null,
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
        );
      }

      if (url.includes('/exports/exp-84/download')) {
        exportDownloaded = true;
        return new Response(new Blob(['# Linear Algebra Demo Notes'], { type: 'text/markdown' }), {
          status: 200,
        });
      }

      if (url.includes('/exports')) {
        return new Response(
          JSON.stringify({
            items: exportCreated
              ? [
                  {
                    id: 'exp-84',
                    user_id: DEMO_USER.id,
                    document_id: 'doc-1-84',
                    format: 'markdown',
                    configuration: {},
                    status: 'completed',
                    progress: 100,
                    execution_mode: 'inline',
                    file_name: 'linear_algebra_demo.md',
                    mime_type: 'text/markdown',
                    file_size: 2048,
                    checksum: 'abc',
                    page_count: 1,
                    validation_report: {},
                    error_message: null,
                    created_at: new Date().toISOString(),
                    updated_at: new Date().toISOString(),
                    completed_at: new Date().toISOString(),
                    expires_at: null,
                  },
                ]
              : [],
            total: exportCreated ? 1 : 0,
            limit: 30,
            offset: 0,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }

      return new Response(JSON.stringify(DEMO_USER), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    // Launch from /welcome -> Start Interactive Walkthrough
    renderWithRouter('/welcome');
    await user.click(screen.getByRole('button', { name: /start interactive walkthrough/i }));

    expect((await screen.findAllByText(/step 1 of 9/i)).length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByRole('heading', { name: /explore takenotes/i }).length,
    ).toBeGreaterThanOrEqual(1);

    // Advance to Step 2 & Step 3 (Sample Lecture & Searchable Transcript)
    await user.click(screen.getByRole('button', { name: /begin step 2/i }));
    expect((await screen.findAllByText(/step 2 of 9/i)).length).toBeGreaterThanOrEqual(1);
    await user.click(screen.getByRole('button', { name: /next step/i }));
    expect((await screen.findAllByText(/step 3 of 9/i)).length).toBeGreaterThanOrEqual(1);

    const searchBox = await screen.findByLabelText(/search demo transcript/i);
    await user.type(searchBox, 'subspace');
    expect(screen.getByText(/closure holds/i)).toBeInTheDocument();

    // Step 4 -> Step 5 (Transcript-to-Notes Comparison)
    await user.click(screen.getByRole('button', { name: /next step/i }));
    expect((await screen.findAllByText(/step 4 of 9/i)).length).toBeGreaterThanOrEqual(1);
    await user.click(screen.getByRole('button', { name: /next step/i }));
    expect(await screen.findByText(/deterministic demo fixture comparison/i)).toBeInTheDocument();

    // Skip Walkthrough & verify Resume Walkthrough restores cleanly without looping
    await user.click(screen.getByRole('button', { name: /skip walkthrough/i }));
    expect(
      await screen.findByRole('button', { name: /resume walkthrough \(step 5\)/i }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /resume walkthrough \(step 5\)/i }));

    // Step 6 (Handwriting Showcase shows Sample Style label)
    await user.click(screen.getByRole('button', { name: /next step/i }));
    expect(
      (await screen.findAllByText(/sample handwriting styles/i)).length,
    ).toBeGreaterThanOrEqual(1);
    expect((await screen.findAllByText(/sample style/i)).length).toBeGreaterThanOrEqual(1);

    const navClasses = screen.getByRole('navigation', { name: /walkthrough steps/i }).className;
    expect(navClasses).toContain('sm:grid-cols-3');
    expect(navClasses).toContain('xl:grid-cols-9');
    // Step 7 -> Step 8 (Export Showcase & real download)
    await user.click(screen.getByRole('button', { name: /next step/i }));
    expect(await screen.findByText(/document studio overview/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /continue to live previews/i }));

    await user.click(screen.getByRole('button', { name: /markdown \(\.md\)/i }));
    await user.click(screen.getByRole('button', { name: /preview format \(markdown\)/i }));
    expect(await screen.findByText(/# Linear Algebra Demo Notes/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /export & prepare download/i }));
    await waitFor(() => expect(exportCreated).toBe(true));

    await user.click(await screen.findByRole('button', { name: /^download$/i }));
    await waitFor(() => expect(exportDownloaded).toBe(true));
    expect(createObjectUrlSpy).toHaveBeenCalled();

    // Step 9 (Finish & Explore Independently)
    await user.click(screen.getByRole('button', { name: /next step/i }));
    expect(
      await screen.findByRole('heading', { name: /walkthrough complete/i }),
    ).toBeInTheDocument();

    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: origCreateObjectUrl,
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: origRevokeObjectUrl,
    });
  });
});

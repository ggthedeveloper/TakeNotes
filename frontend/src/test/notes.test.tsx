import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { NotesViewer } from '@/features/notes/NotesViewer';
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
  id: 'doc-p4-1',
  user_id: 'user-1',
  lecture_id: 'lec-1',
  source_id: 'src-p4',
  analysis_id: 'an-1',
  title: 'Gradient Descent — Detailed Notes',
  generation_mode: 'detailed' as const,
  language: 'en' as const,
  status: 'completed',
  version: 1,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
  coverage_report: {
    total_concepts: 2,
    covered_concepts: 2,
    total_definitions: 1,
    covered_definitions: 1,
    total_examples: 1,
    covered_examples: 1,
    total_equations: 1,
    covered_equations: 1,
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
    document_id: 'doc-p4-1',
    title: 'Gradient Descent — Detailed Notes',
    subtitle: 'Machine Learning · Optimization',
    generation_mode: 'detailed' as const,
    language: 'en' as const,
    scope: 'lecture' as const,
    overview: 'Covers iterative optimization using gradient steps.',
    learning_objectives: ['Understand learning rate', 'Apply update rule'],
    table_of_contents: [
      {
        section_id: 'sec-1',
        title: 'Gradient Descent Rule',
        sequence_number: 1,
        start_time: 0,
        end_time: 60,
        lecture_title: null,
      },
    ],
    sections: [
      {
        section_id: 'sec-1',
        title: 'Gradient Descent Rule',
        sequence_number: 1,
        lecture_id: 'lec-1',
        lecture_title: null,
        topic_id: 't1',
        summary: 'Core weight update equation.',
        start_time: 0,
        end_time: 60,
        covered_concept_ids: ['c1', 'c2'],
        covered_definition_ids: ['d1'],
        covered_example_ids: ['ex1'],
        covered_equation_ids: ['eq1'],
        blocks: [
          {
            block_id: 'b-eq',
            block_type: 'equation' as const,
            title: 'Update Rule',
            text: 'Parameter update step',
            items: [],
            latex: '2 + 3 = 5',
            variables: { lr: 'Learning rate' },
            steps: [],
            table_headers: [],
            table_rows: [],
            diagram: null,
            solved_problem: null,
            answer: null,
            callout_kind: null,
            evidence_origin: 'transcript_supported' as const,
            verification_status: 'verified' as const,
            verification_note: 'Numerical equality verified deterministically.',
            source_references: [
              {
                transcript_segment_ids: ['seg-1'],
                start_time: 5,
                end_time: 18,
                source_text: 'theta_new = theta - alpha * grad',
              },
            ],
          },
          {
            block_id: 'b-fc',
            block_type: 'revision_flashcard' as const,
            title: 'What happens if learning rate is too high?',
            text: 'Recall divergence behavior.',
            items: [],
            latex: null,
            variables: {},
            steps: [],
            table_headers: [],
            table_rows: [],
            diagram: null,
            solved_problem: null,
            answer: 'Updates overshoot the minimum and diverge.',
            callout_kind: null,
            evidence_origin: 'transcript_supported' as const,
            verification_status: null,
            verification_note: null,
            source_references: [],
          },
        ],
        subsections: [],
        source_references: [],
      },
    ],
    formula_sheet: [
      {
        equation_id: 'eq1',
        name: 'Update Rule',
        latex: '2 + 3 = 5',
        variables: {},
        conditions: null,
        verification_status: 'verified' as const,
        source_references: [],
      },
    ],
    glossary: [
      {
        definition_id: 'd1',
        term: 'Learning Rate',
        definition: 'Scalar step size multiplier.',
        context: '',
        source_references: [],
      },
    ],
    exam_checklist: ['State convergence conditions'],
    quick_revision_summary: ['Small steps guarantee descent'],
    provider: 'mock',
    model: 'mock-v1',
    coverage_report: {
      total_concepts: 2,
      covered_concepts: 2,
      total_definitions: 1,
      covered_definitions: 1,
      total_examples: 1,
      covered_examples: 1,
      total_equations: 1,
      covered_equations: 1,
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
  },
};

describe('TakeNotes Phase 4 Notes Generation & Studio UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setSession('fake-jwt', mockUser);
  });

  it('generates notes from SourceWorkspacePage and lists link to Notes Studio', async () => {
    const user = userEvent.setup();
    let generated = false;

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.includes('/sources/src-p4/notes') && method === 'GET') {
        return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
      }
      if (url.includes('/sources/src-p4') && method === 'GET' && !url.includes('/jobs')) {
        return jsonResponse({
          id: 'src-p4',
          project_id: 'proj-1',
          user_id: 'user-1',
          source_type: 'video',
          original_url: 'https://www.youtube.com/watch?v=abc123def45',
          youtube_playlist_id: null,
          title: 'Optimization Lecture',
          channel_title: 'ML Lab',
          metadata_json: {},
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          lectures: [
            {
              id: 'lec-1',
              source_id: 'src-p4',
              youtube_video_id: 'abc123def45',
              title: 'Gradient Descent',
              channel_title: 'ML Lab',
              duration_seconds: 600,
              playlist_position: 1,
              selected: true,
              processing_status: 'completed',
              has_transcript: true,
              transcript_language: 'en',
              metadata_json: {},
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          ],
        });
      }
      if (url.includes('/sources/src-p4/jobs')) {
        return jsonResponse([]);
      }
      if (url.includes('/sources/src-p4/analysis')) {
        return jsonResponse({ detail: 'none' }, 404);
      }
      if (url.includes('/system/providers')) {
        return jsonResponse({
          default_provider: 'mock',
          default_model: 'mock-v1',
          providers: [
            {
              name: 'mock',
              display_name: 'Mock',
              capabilities: ['llm'],
              requires_api_key: false,
              env_var_name: null,
              is_implemented: true,
              is_configured: true,
              default_model: 'mock-v1',
              supported_models: ['mock-v1'],
              notes: '',
            },
          ],
        });
      }
      if (url.includes('/lectures/lec-1/notes') && method === 'POST') {
        generated = true;
        return jsonResponse(
          {
            document: sampleDoc,
            job: {
              id: 'job-p4-1',
              user_id: 'user-1',
              document_id: 'doc-p4-1',
              provider: 'mock',
              model: 'mock-v1',
              status: 'completed',
              progress: 100,
              attempts: 1,
              max_attempts: 3,
              execution_mode: 'in_process_fallback',
              error_code: null,
              error_message: null,
              token_usage: { total_tokens: 150 },
              completed_at: new Date().toISOString(),
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
            },
          },
          202,
        );
      }
      if (url.includes('/lectures/lec-1/notes') && method === 'GET') {
        return jsonResponse({
          items: generated ? [sampleDoc] : [],
          total: generated ? 1 : 0,
          limit: 20,
          offset: 0,
        });
      }
      if (url.includes('/notes/jobs/job-p4-1')) {
        return jsonResponse({
          id: 'job-p4-1',
          status: 'completed',
          progress: 100,
          attempts: 1,
          max_attempts: 3,
        });
      }
      return jsonResponse({});
    });
    vi.stubGlobal('fetch', fetchMock);

    renderRoute('/sources/src-p4');

    const generateBtn = await screen.findByRole('button', { name: /Generate Structured Notes/i });
    await user.click(generateBtn);

    await waitFor(() => {
      expect(screen.getByText('Open Notes Studio')).toBeInTheDocument();
    });
  });

  it('supports NotesStudioPage reading, flashcard reveal, editing, conflict alert, and version restore', async () => {
    const user = userEvent.setup();
    let currentDoc = { ...sampleDoc, version: 2 };
    let forceConflict = false;

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.endsWith('/notes/doc-p4-1') && method === 'GET') {
        return jsonResponse(currentDoc);
      }
      if (url.endsWith('/notes/doc-p4-1') && method === 'PATCH') {
        if (forceConflict) {
          return jsonResponse(
            {
              error: {
                code: 'conflict',
                message: 'Document version conflict detected; another edit was saved first.',
              },
            },
            409,
          );
        }
        const body = JSON.parse(String(init?.body ?? '{}'));
        currentDoc = {
          ...currentDoc,
          version: currentDoc.version + 1,
          title: body.title ?? currentDoc.title,
          document_content: body.document_content,
        };
        return jsonResponse(currentDoc);
      }
      if (url.endsWith('/versions')) {
        return jsonResponse([
          {
            id: 'ver-2',
            document_id: 'doc-p4-1',
            version_number: 2,
            change_summary: 'Manual edit',
            document_content: currentDoc.document_content,
            coverage_report: currentDoc.coverage_report,
            created_at: new Date().toISOString(),
          },
          {
            id: 'ver-1',
            document_id: 'doc-p4-1',
            version_number: 1,
            change_summary: 'Initial generated notes',
            document_content: sampleDoc.document_content,
            coverage_report: sampleDoc.coverage_report,
            created_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.endsWith('/restore') && method === 'POST') {
        currentDoc = { ...sampleDoc, version: currentDoc.version + 1 };
        return jsonResponse(currentDoc);
      }
      if (url.endsWith('/coverage')) {
        return jsonResponse(sampleDoc.coverage_report);
      }
      return jsonResponse({});
    });
    vi.stubGlobal('fetch', fetchMock);

    renderRoute('/notes/doc-p4-1');

    expect(
      await screen.findByText('What happens if learning rate is too high?'),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Reveal Answer/i }));
    expect(screen.getByText('Updates overshoot the minimum and diverge.')).toBeInTheDocument();

    // Open Coverage report & Version History
    await user.click(screen.getByRole('button', { name: /Coverage \(100%\)/i }));
    expect(screen.getByText('Overall Coverage')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Versions \(2\)/i }));
    await user.click(screen.getByRole('button', { name: /Restore v1/i }));
    await waitFor(() => {
      expect(screen.getByText(/completed • v3/i)).toBeInTheDocument();
    });

    // Switch to Edit Notes, modify title, and save
    await user.click(screen.getByRole('button', { name: /Edit Notes/i }));
    const titleInput = screen.getByLabelText('Document Title');
    await user.clear(titleInput);
    await user.type(titleInput, 'Edited Gradient Notes');
    await user.click(screen.getByRole('button', { name: /Save Version/i }));

    await waitFor(() => {
      expect(screen.getByText(/completed • v4/i)).toBeInTheDocument();
    });

    // Trigger 409 conflict alert
    forceConflict = true;
    await user.click(screen.getByRole('button', { name: /Save Version/i }));
    await waitFor(() => {
      expect(screen.getByText('Version Conflict (409)')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Reload Latest Version/i })).toBeInTheDocument();
    });
  });

  it('renders KaTeX math and safe SVG Mermaid diagrams with clean fallback for invalid or unsafe input', async () => {
    const user = userEvent.setup();
    render(
      <NotesViewer
        doc={{
          title: 'Math and Diagram Render Audit',
          subtitle: '',
          generation_mode: 'detailed',
          scope: 'lecture',
          language: 'en',
          overview:
            'Checks KaTeX inline $A\\mathbf{v} = \\lambda\\mathbf{v}$ and currency $10 and $20 safely.',
          learning_objectives: [],
          table_of_contents: [],
          sections: [
            {
              section_id: 'sec-math',
              sequence_number: 1,
              title: 'Equations & Flow',
              summary: '',
              lecture_id: 'lec-1',
              lecture_title: 'Lecture 1',
              topic_id: null,
              start_time: 0,
              end_time: 10,
              covered_concept_ids: [],
              covered_definition_ids: [],
              covered_example_ids: [],
              covered_equation_ids: [],
              source_references: [],
              blocks: [
                {
                  block_id: 'eq-valid',
                  block_type: 'equation',
                  title: 'Eigenvalue Equation',
                  text: '',
                  latex: 'A\\mathbf{v} = \\lambda \\mathbf{v}',
                  steps: [],
                  items: [],
                  variables: {},
                  table_headers: [],
                  table_rows: [],
                  callout_kind: null,
                  answer: null,
                  diagram: null,
                  solved_problem: null,
                  verification_status: 'verified',
                  verification_note: null,
                  evidence_origin: 'transcript_supported',
                  source_references: [],
                },
                {
                  block_id: 'eq-unsafe',
                  block_type: 'equation',
                  title: 'Invalid or Unsafe Latex',
                  text: '',
                  latex: '\\href{javascript:alert(1)}{evil} + \\unknownmacro{x}',
                  steps: [],
                  items: [],
                  variables: {},
                  table_headers: [],
                  table_rows: [],
                  callout_kind: null,
                  answer: null,
                  diagram: null,
                  solved_problem: null,
                  verification_status: null,
                  verification_note: null,
                  evidence_origin: 'transcript_supported',
                  source_references: [],
                },
                {
                  block_id: 'diag-valid',
                  block_type: 'diagram_spec',
                  title: 'Valid Flow',
                  text: '',
                  latex: null,
                  steps: [],
                  items: [],
                  variables: {},
                  table_headers: [],
                  table_rows: [],
                  callout_kind: null,
                  answer: null,
                  diagram: {
                    diagram_id: 'd-1',
                    diagram_type: 'flowchart',
                    title: 'Vector Space Flow',
                    mermaid_code:
                      'flowchart TD\nA[Vector Space V] --> B[Subspace Test]\nB --> C[Basis]',
                    concept_labels: [],
                    caption: 'Grounded concept flow.',
                    is_grounded: true,
                    source_references: [],
                  },
                  solved_problem: null,
                  verification_status: null,
                  verification_note: null,
                  evidence_origin: 'transcript_supported',
                  source_references: [],
                },
                {
                  block_id: 'diag-invalid',
                  block_type: 'diagram_spec',
                  title: 'Unsupported Syntax Fallback',
                  text: '',
                  latex: null,
                  steps: [],
                  items: [],
                  variables: {},
                  table_headers: [],
                  table_rows: [],
                  callout_kind: null,
                  answer: null,
                  diagram: {
                    diagram_id: 'd-2',
                    diagram_type: 'flowchart',
                    title: 'Raw Mermaid Fallback',
                    mermaid_code: 'pie title UnparsedSyntax\n"Alpha" : 50',
                    concept_labels: [],
                    caption: '',
                    is_grounded: false,
                    source_references: [],
                  },
                  solved_problem: null,
                  verification_status: null,
                  verification_note: null,
                  evidence_origin: 'transcript_supported',
                  source_references: [],
                },
              ],
              subsections: [],
            },
          ],
          formula_sheet: [],
          glossary: [],
          exam_checklist: [],
          quick_revision_summary: [],
          provider: 'mock',
          model: 'mock-lecture-v1',
          coverage_report: {
            total_concepts: 0,
            covered_concepts: 0,
            total_definitions: 0,
            covered_definitions: 0,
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
        }}
      />,
    );

    // Valid LaTeX (equation block + inline prose math) renders KaTeX markup while currency stays plain text
    expect(document.querySelectorAll('.katex').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/and currency \$10 and \$20 safely\./)).toBeInTheDocument();
    // Unsafe \href / unsupported macro falls back safely with zero links or scripts
    expect(document.querySelector('a[href*="javascript"]')).toBeNull();
    expect(screen.getByText(/\\unknownmacro\{x\}/)).toBeInTheDocument();

    // Valid Mermaid renders an accessible <svg role="img"> with node labels & source toggle
    const svg = screen.getByRole('img', { name: 'Vector Space Flow' });
    expect(svg.tagName.toLowerCase()).toBe('svg');
    expect(screen.getByText('Subspace Test')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /View Source/i }));
    expect(screen.getByText(/flowchart TD/)).toBeInTheDocument();

    // Unsupported Mermaid syntax falls back cleanly to preformatted text
    expect(screen.getByText(/pie title UnparsedSyntax/)).toBeInTheDocument();
  });
});

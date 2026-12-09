import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { createQueryClient } from '@/services/queryClient';
import { useAuthStore } from '@/stores/authStore';

function renderWorkspace(path = '/sources/src-p3') {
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

describe('TakeNotes Phase 3 Lecture Understanding UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setSession('fake-jwt', mockUser);
  });

  it('starts lecture analysis, renders structured output tabs, navigates timestamps, and displays playlist synthesis', async () => {
    const user = userEvent.setup();
    let hasAnalysis = false;
    let hasPlaylistAnalysis = false;

    const analysisRecord = {
      id: 'an-1',
      lecture_id: 'lec-1',
      user_id: 'user-1',
      provider: 'mock',
      model: 'mock-lecture-v1',
      output_language: 'en',
      analysis_depth: 'standard',
      analysis_version: 1,
      status: 'completed',
      config_metadata: { max_chunk_tokens: 1800, overlap_tokens: 200 },
      token_usage: { estimated_input_tokens: 120, total_tokens: 240 },
      error_code: null,
      error_message: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      structured_output: {
        lecture_id: 'lec-1',
        lecture_title: 'Linear Algebra Lecture 1',
        detected_language: 'en',
        output_language: 'en',
        subject: 'Mathematics',
        main_topic: 'Eigenvalues & Eigenvectors',
        overview: 'Explores Ax = lambda x and characteristic equations.',
        learning_objectives: ['Compute eigenvalues from det(A - lambda I) = 0'],
        topic_sequence: [
          {
            topic_id: 'topic_1',
            title: 'Characteristic Polynomial',
            description: 'Solving for lambda.',
            subtopics: ['Determinant'],
            sequence_number: 1,
            start_time: 0,
            end_time: 10,
            concept_ids: ['concept_1'],
            source_references: [
              {
                transcript_segment_ids: ['seg-2'],
                start_time: 5,
                end_time: 10,
                source_text: 'det(A - lambda I) = 0',
              },
            ],
          },
        ],
        teaching_sequence: [
          {
            step_number: 1,
            stage_type: 'explanation',
            title: 'Eigenvector Equation',
            summary: 'A v = lambda v',
            start_time: 0,
            end_time: 5,
            referenced_ids: ['concept_1'],
            source_references: [
              {
                transcript_segment_ids: ['seg-1'],
                start_time: 0,
                end_time: 5,
                source_text: 'A v = lambda v',
              },
            ],
          },
        ],
        concepts: [
          {
            concept_id: 'concept_1',
            title: 'Eigenvector',
            definition: 'Non-zero vector scaled by linear transformation A.',
            detailed_explanation: 'Satisfies A v = lambda v.',
            importance: 'Core spectral concept',
            sequence_number: 1,
            prerequisites: [],
            related_concepts: [],
            evidence_origin: 'transcript_supported',
            source_references: [
              {
                transcript_segment_ids: ['seg-1'],
                start_time: 0,
                end_time: 5,
                source_text: 'A v = lambda v',
              },
            ],
          },
        ],
        definitions: [],
        examples: [],
        equations: [
          {
            equation_id: 'eq_1',
            description: 'Eigenvalue relation',
            latex_expression: 'A v = \\lambda v',
            variables: { A: 'matrix' },
            units: {},
            derivation_steps: ['Start with Av = lambda v'],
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
                end_time: 5,
                source_text: 'A v = lambda v',
              },
            ],
          },
        ],
        comparisons: [],
        important_points: [],
        conclusion: 'Eigenvalues govern scaling along eigenvectors.',
        source_coverage: 1.0,
        quality_report: {
          transcript_coverage: 1.0,
          covered_segment_count: 2,
          total_segment_count: 2,
          unsupported_claims: [],
          missing_sections: [],
          uncertain_extractions: [],
          invalid_reference_count: 0,
          schema_validation_status: 'valid',
        },
      },
    };

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/auth/me')) {
        return new Response(JSON.stringify(mockUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/providers')) {
        return new Response(
          JSON.stringify({
            default_provider: 'mock',
            default_model: 'mock-lecture-v1',
            providers: [
              {
                name: 'mock',
                display_name: 'Mock Provider',
                capabilities: ['llm'],
                requires_api_key: false,
                env_var_name: null,
                is_implemented: true,
                is_configured: true,
                default_model: 'mock-lecture-v1',
                supported_models: ['mock-lecture-v1'],
                notes: 'Mock',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/sources/src-p3')) {
        return new Response(
          JSON.stringify({
            id: 'src-p3',
            project_id: null,
            user_id: 'user-1',
            source_type: 'youtube_playlist',
            source_url: 'https://www.youtube.com/playlist?list=PL1234567890',
            original_url: 'https://www.youtube.com/playlist?list=PL1234567890',
            youtube_video_id: null,
            youtube_playlist_id: 'PL1234567890',
            title: 'Linear Algebra Playlist',
            description: null,
            channel_name: 'MIT OCW',
            channel_id: null,
            thumbnail_url: null,
            total_videos: 2,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            lectures: [
              {
                id: 'lec-1',
                source_id: 'src-p3',
                youtube_video_id: 'vid11111111',
                title: 'Linear Algebra Lecture 1',
                description: null,
                channel_name: 'MIT OCW',
                channel_id: null,
                duration_seconds: 600,
                published_at: null,
                original_url: 'https://www.youtube.com/watch?v=vid11111111',
                playlist_position: 0,
                thumbnail_url: null,
                availability_status: 'available',
                processing_status: 'completed',
                is_selected: true,
                has_transcript: true,
                has_uploaded_audio: false,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
              {
                id: 'lec-2',
                source_id: 'src-p3',
                youtube_video_id: 'vid22222222',
                title: 'Linear Algebra Lecture 2',
                description: null,
                channel_name: 'MIT OCW',
                channel_id: null,
                duration_seconds: 600,
                published_at: null,
                original_url: 'https://www.youtube.com/watch?v=vid22222222',
                playlist_position: 1,
                thumbnail_url: null,
                availability_status: 'available',
                processing_status: 'pending',
                is_selected: true,
                has_transcript: false,
                has_uploaded_audio: false,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/jobs')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/lectures/lec-1/analyze') && init?.method === 'POST') {
        hasAnalysis = true;
        return new Response(
          JSON.stringify({
            analysis: analysisRecord,
            job: {
              id: 'job-a1',
              user_id: 'user-1',
              source_id: 'src-p3',
              lecture_id: 'lec-1',
              job_type: 'lecture_analysis',
              status: 'completed',
              progress: 100,
              attempts: 1,
              max_attempts: 3,
              execution_mode: 'in_process_fallback',
              error_code: null,
              error_message: null,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
              completed_at: new Date().toISOString(),
            },
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/lectures/lec-1/analysis')) {
        if (!hasAnalysis) {
          return new Response(
            JSON.stringify({ error: { code: 'not_found', message: 'No analysis yet.' } }),
            { status: 404, headers: { 'Content-Type': 'application/json' } },
          );
        }
        return new Response(JSON.stringify(analysisRecord), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/analysis/history')) {
        return new Response(
          JSON.stringify({
            items: hasAnalysis ? [analysisRecord] : [],
            total: hasAnalysis ? 1 : 0,
            limit: 20,
            offset: 0,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/lectures/lec-1/transcript')) {
        return new Response(
          JSON.stringify({
            id: 'tx-1',
            lecture_id: 'lec-1',
            language: 'en',
            original_language: 'en',
            source_method: 'subtitle_upload_srt',
            full_text: 'A v = lambda v. det(A - lambda I) = 0.',
            status: 'completed',
            failure_reason: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            segments: [
              {
                id: 'seg-1',
                sequence_number: 1,
                start_time: 0,
                end_time: 5,
                text: 'A v = lambda v.',
              },
              {
                id: 'seg-2',
                sequence_number: 2,
                start_time: 5,
                end_time: 10,
                text: 'det(A - lambda I) = 0.',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/sources/src-p3/analyze') && init?.method === 'POST') {
        hasPlaylistAnalysis = true;
        return new Response(
          JSON.stringify({
            analysis: {
              id: 'pl-1',
              source_id: 'src-p3',
              user_id: 'user-1',
              provider: 'mock',
              model: 'mock-lecture-v1',
              output_language: 'en',
              analysis_version: 1,
              status: 'completed',
              structured_output: null,
              token_usage: {},
              error_code: null,
              error_message: null,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
              completed_at: new Date().toISOString(),
            },
            job: {
              id: 'job-pl',
              user_id: 'user-1',
              source_id: 'src-p3',
              lecture_id: null,
              job_type: 'playlist_analysis',
              status: 'completed',
              progress: 100,
              attempts: 1,
              max_attempts: 3,
              execution_mode: 'in_process_fallback',
              error_code: null,
              error_message: null,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
              completed_at: new Date().toISOString(),
            },
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/sources/src-p3/analysis')) {
        if (!hasPlaylistAnalysis) {
          return new Response(
            JSON.stringify({ error: { code: 'not_found', message: 'Not analyzed yet.' } }),
            { status: 404, headers: { 'Content-Type': 'application/json' } },
          );
        }
        return new Response(
          JSON.stringify({
            id: 'pl-1',
            source_id: 'src-p3',
            user_id: 'user-1',
            provider: 'mock',
            model: 'mock-lecture-v1',
            output_language: 'en',
            analysis_version: 1,
            status: 'completed',
            structured_output: {
              source_id: 'src-p3',
              playlist_title: 'Linear Algebra Playlist',
              output_language: 'en',
              subject_overview: 'Synthesized 1 analyzed lecture.',
              lecture_summaries: [],
              combined_topic_sequence: [
                {
                  sequence_number: 1,
                  lecture_id: 'lec-1',
                  lecture_title: 'Linear Algebra Lecture 1',
                  topic_title: 'Characteristic Polynomial',
                  description: 'Solving for lambda.',
                  start_time: 0,
                  end_time: 10,
                },
              ],
              repeated_concepts: [
                {
                  concept_title: 'Eigenvector',
                  lecture_ids: ['lec-1', 'lec-2'],
                  lecture_titles: ['Linear Algebra Lecture 1', 'Linear Algebra Lecture 2'],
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
      return new Response('{}', { status: 404 });
    });

    renderWorkspace();

    // Open Understand Lecture dashboard for Lecture 1
    const understandBtn = await screen.findByRole('button', { name: /understand lecture/i });
    await user.click(understandBtn);

    expect(
      await screen.findByText(/lecture understanding engine — linear algebra lecture 1/i),
    ).toBeInTheDocument();

    // Start analysis
    await user.click(screen.getByRole('button', { name: /analyze lecture/i }));
    expect(await screen.findByText('Eigenvalues & Eigenvectors')).toBeInTheDocument();
    expect(screen.getByText(/coverage 100%/i)).toBeInTheDocument();

    // Switch to Equations tab and verify LaTeX
    await user.click(screen.getByRole('button', { name: /equations & points/i }));
    expect(await screen.findByText('Eigenvalue relation')).toBeInTheDocument();

    // Click timestamp reference pill to jump to & highlight TranscriptViewer segment
    await user.click(screen.getByRole('button', { name: /00:00–00:05/i }));
    await waitFor(() => {
      const segEl = screen.getByText('A v = lambda v.').closest('[data-highlighted]');
      expect(segEl).toHaveAttribute('data-highlighted', 'true');
    });

    // Run Playlist Analysis
    await user.click(screen.getByRole('button', { name: /analyze playlist/i }));
    expect(await screen.findByText(/synthesized 1 analyzed lecture/i)).toBeInTheDocument();
    expect(screen.getByText(/eigenvector \(2 lectures\)/i)).toBeInTheDocument();
  });
});

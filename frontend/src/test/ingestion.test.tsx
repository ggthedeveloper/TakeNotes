import { QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '@/App';
import { createQueryClient } from '@/services/queryClient';
import { useAuthStore } from '@/stores/authStore';

function renderRoute(initialPath: string) {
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

const mockUser = {
  id: 'user-1',
  name: 'Ada Lovelace',
  email: 'ada@example.com',
  is_active: true,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

describe('TakeNotes Phase 2 Ingestion UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setSession('fake-jwt', mockUser);
  });

  it('validates YouTube URL, previews single video, and renders video details', async () => {
    const user = userEvent.setup();

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/auth/me')) {
        return new Response(JSON.stringify(mockUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/projects') || (url.includes('/sources') && init?.method !== 'POST')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/sources/preview')) {
        return new Response(
          JSON.stringify({
            detected_type: 'video',
            canonical_url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
            youtube_video_id: 'dQw4w9WgXcQ',
            youtube_playlist_id: null,
            title: 'MIT 18.06 Lecture 1',
            description: 'Geometry of linear equations',
            channel_name: 'MIT OpenCourseWare',
            channel_id: 'UC_MIT',
            thumbnail_url: null,
            total_videos: 1,
            videos: [
              {
                youtube_video_id: 'dQw4w9WgXcQ',
                title: 'MIT 18.06 Lecture 1',
                channel_name: 'MIT OpenCourseWare',
                duration_seconds: 2400,
                original_url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
                playlist_position: 0,
                availability_status: 'available',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response('{}', { status: 404 });
    });

    renderRoute('/create');

    const input = screen.getByLabelText(/youtube video or playlist url/i);
    await user.type(input, 'https://evil.example.com/watch?v=123');
    await user.click(screen.getByRole('button', { name: /^preview$/i }));
    expect(
      await screen.findAllByText(/url must belong to youtube\.com or youtu\.be/i),
    ).not.toHaveLength(0);

    await user.clear(input);
    await user.type(input, 'https://www.youtube.com/watch?v=dQw4w9WgXcQ');
    expect(screen.getByText(/detected: single video/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^preview$/i }));
    expect(await screen.findAllByText('MIT 18.06 Lecture 1')).not.toHaveLength(0);
    expect(screen.getByText('40:00')).toBeInTheDocument();
  });

  it('previews playlist and toggles lecture selection and select all / deselect all', async () => {
    const user = userEvent.setup();

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/auth/me')) {
        return new Response(JSON.stringify(mockUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/projects') || (url.includes('/sources') && init?.method !== 'POST')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/sources/preview')) {
        return new Response(
          JSON.stringify({
            detected_type: 'playlist',
            canonical_url: 'https://www.youtube.com/playlist?list=PL1234567890',
            youtube_video_id: null,
            youtube_playlist_id: 'PL1234567890',
            title: 'Full Algorithms Playlist',
            channel_name: 'CS Dept',
            total_videos: 2,
            videos: [
              {
                youtube_video_id: 'vidAAAAAAAA',
                title: 'Lecture 1: Sorting',
                channel_name: 'CS Dept',
                duration_seconds: 600,
                original_url: 'https://www.youtube.com/watch?v=vidAAAAAAAA',
                playlist_position: 0,
                availability_status: 'available',
              },
              {
                youtube_video_id: 'vidBBBBBBBB',
                title: 'Lecture 2: Graphs',
                channel_name: 'CS Dept',
                duration_seconds: 900,
                original_url: 'https://www.youtube.com/watch?v=vidBBBBBBBB',
                playlist_position: 1,
                availability_status: 'available',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response('{}', { status: 404 });
    });

    renderRoute('/create');
    await user.type(
      screen.getByLabelText(/youtube video or playlist url/i),
      'https://www.youtube.com/playlist?list=PL1234567890',
    );
    await user.click(screen.getByRole('button', { name: /^preview$/i }));

    expect(await screen.findByText('Full Algorithms Playlist')).toBeInTheDocument();
    expect(screen.getByText(/2 of 2 lectures selected/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /deselect all/i }));
    expect(screen.getByText(/0 of 2 lectures selected/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^select all$/i }));
    expect(screen.getByText(/2 of 2 lectures selected/i)).toBeInTheDocument();

    await user.click(screen.getByLabelText(/select lecture 1: sorting/i));
    expect(screen.getByText(/1 of 2 lectures selected/i)).toBeInTheDocument();
  });

  it('renders source workspace, handles subtitle & audio upload, jobs, and transcript viewer', async () => {
    const user = userEvent.setup();
    let hasTranscript = false;
    let subtitleUploaded = false;
    let audioUploaded = false;

    const baseSource = {
      id: 'src-1',
      project_id: null,
      user_id: 'user-1',
      source_type: 'youtube_video',
      source_url: 'https://www.youtube.com/watch?v=vidAAAAAAAA',
      original_url: 'https://www.youtube.com/watch?v=vidAAAAAAAA',
      youtube_video_id: 'vidAAAAAAAA',
      youtube_playlist_id: null,
      title: 'Linear Algebra Lecture 1',
      description: null,
      channel_name: 'MIT OCW',
      channel_id: null,
      thumbnail_url: null,
      total_videos: 1,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/auth/me')) {
        return new Response(JSON.stringify(mockUser), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/sources/src-1')) {
        return new Response(
          JSON.stringify({
            ...baseSource,
            lectures: [
              {
                id: 'lec-1',
                source_id: 'src-1',
                youtube_video_id: 'vidAAAAAAAA',
                title: 'Linear Algebra Lecture 1',
                description: null,
                channel_name: 'MIT OCW',
                channel_id: null,
                duration_seconds: 1200,
                published_at: null,
                original_url: 'https://www.youtube.com/watch?v=vidAAAAAAAA',
                playlist_position: 0,
                thumbnail_url: null,
                availability_status: 'available',
                processing_status: hasTranscript ? 'completed' : 'pending',
                is_selected: true,
                has_transcript: hasTranscript,
                has_uploaded_audio: audioUploaded,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/jobs')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 'job-1',
                user_id: 'user-1',
                source_id: 'src-1',
                lecture_id: 'lec-1',
                job_type: 'transcript_acquire',
                status: 'failed',
                progress: 100,
                attempts: 1,
                max_attempts: 3,
                execution_mode: 'in_process_fallback',
                error_code: 'bad_request',
                error_message: 'YouTube Data API caption downloads require video-owner OAuth.',
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                completed_at: new Date().toISOString(),
              },
            ],
            total: 1,
            limit: 50,
            offset: 0,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/transcript/upload') && init?.method === 'POST') {
        subtitleUploaded = true;
        hasTranscript = true;
        return new Response(
          JSON.stringify({
            id: 'tx-1',
            lecture_id: 'lec-1',
            language: 'en',
            original_language: 'en',
            source_method: 'subtitle_upload_srt',
            full_text: 'Welcome to linear algebra.',
            status: 'completed',
            failure_reason: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            segments: [
              {
                id: 'seg-1',
                sequence_number: 1,
                start_time: 1.0,
                end_time: 4.0,
                text: 'Welcome to linear algebra.',
              },
            ],
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/lectures/lec-1/audio') && init?.method === 'POST') {
        audioUploaded = true;
        return new Response(
          JSON.stringify({
            id: 'job-2',
            user_id: 'user-1',
            source_id: 'src-1',
            lecture_id: 'lec-1',
            job_type: 'audio_transcribe',
            status: 'pending',
            progress: 0,
            attempts: 0,
            max_attempts: 3,
            execution_mode: 'in_process_fallback',
            error_code: null,
            error_message: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            completed_at: null,
          }),
          { status: 202, headers: { 'Content-Type': 'application/json' } },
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
            full_text: 'Welcome to linear algebra.',
            status: 'completed',
            failure_reason: null,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            segments: [
              {
                id: 'seg-1',
                sequence_number: 1,
                start_time: 1.0,
                end_time: 4.0,
                text: 'Welcome to linear algebra.',
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response('{}', { status: 404 });
    });

    renderRoute('/sources/src-1');

    // Loading state then source + failed job explanation rendered
    expect(screen.getByText(/loading lecture workspace/i)).toBeInTheDocument();
    expect(await screen.findAllByText('Linear Algebra Lecture 1')).not.toHaveLength(0);
    expect(
      await screen.findByText(/youtube data api caption downloads require video-owner oauth/i),
    ).toBeInTheDocument();

    // Subtitle upload modal
    await user.click(screen.getByRole('button', { name: /upload srt\/vtt/i }));
    const fileInput = screen.getByLabelText(/subtitle file/i);
    const srtFile = new File(
      ['1\n00:00:01,000 --> 00:00:04,000\nWelcome to linear algebra.\n'],
      'lec.srt',
      {
        type: 'text/plain',
      },
    );
    await user.upload(fileInput, srtFile);
    await user.click(screen.getByRole('button', { name: /upload & parse subtitles/i }));

    await waitFor(() => expect(subtitleUploaded).toBe(true));

    // Open Transcript Viewer
    const viewBtn = await screen.findByRole('button', { name: /view transcript/i });
    await user.click(viewBtn);
    expect(await screen.findByText('Welcome to linear algebra.')).toBeInTheDocument();
    expect(screen.getByText('SRT Subtitle Upload')).toBeInTheDocument();

    // Audio upload modal enforces authorization checkbox before submitting
    await user.click(screen.getByRole('button', { name: /upload audio/i }));
    const audioInput = screen.getByLabelText(/audio file/i);
    const wavFile = new File(['RIFF0000WAVE'], 'lecture.wav', { type: 'audio/wav' });
    await user.upload(audioInput, wavFile);
    await user.click(screen.getByRole('button', { name: /upload & start transcription/i }));
    expect(await screen.findByText(/must confirm you are authorized/i)).toBeInTheDocument();

    await user.click(screen.getByRole('checkbox', { name: /i confirm that i own/i }));
    await user.click(screen.getByRole('button', { name: /upload & start transcription/i }));
    await waitFor(() => expect(audioUploaded).toBe(true));
  });

  it('creates an offline manual transcript lecture and opens source workspace', async () => {
    const user = userEvent.setup();
    let capturedBody: Record<string, string> | undefined;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/projects')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/sources?limit=20&offset=0')) {
        return new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/sources/manual') && init?.method === 'POST') {
        capturedBody = JSON.parse(String(init.body || '{}')) as Record<string, string>;
        return new Response(
          JSON.stringify({
            id: 'src-manual',
            project_id: 'proj-new',
            user_id: 'u1',
            source_type: 'manual_transcript',
            source_url: 'manual://transcript/manual_abc',
            original_url: 'manual://transcript/manual_abc',
            youtube_video_id: null,
            youtube_playlist_id: null,
            title: 'Eigenvalues Manual Lecture',
            description: null,
            channel_name: 'Manual Transcript',
            channel_id: null,
            thumbnail_url: null,
            total_videos: 1,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            lectures: [
              {
                id: 'lec-manual',
                source_id: 'src-manual',
                youtube_video_id: 'manual_abc',
                title: 'Eigenvalues Manual Lecture',
                description: null,
                channel_name: 'Manual Transcript',
                channel_id: null,
                duration_seconds: 15,
                published_at: null,
                original_url: 'manual://transcript/manual_abc',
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
            ],
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/sources/src-manual')) {
        return new Response(
          JSON.stringify({
            id: 'src-manual',
            project_id: 'proj-new',
            user_id: 'u1',
            source_type: 'manual_transcript',
            source_url: 'manual://transcript/manual_abc',
            original_url: 'manual://transcript/manual_abc',
            youtube_video_id: null,
            youtube_playlist_id: null,
            title: 'Eigenvalues Manual Lecture',
            description: null,
            channel_name: 'Manual Transcript',
            channel_id: null,
            thumbnail_url: null,
            total_videos: 1,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            lectures: [
              {
                id: 'lec-manual',
                source_id: 'src-manual',
                youtube_video_id: 'manual_abc',
                title: 'Eigenvalues Manual Lecture',
                description: null,
                channel_name: 'Manual Transcript',
                channel_id: null,
                duration_seconds: 15,
                published_at: null,
                original_url: 'manual://transcript/manual_abc',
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
      return new Response('{}', { status: 404 });
    });

    renderRoute('/create');
    await user.click(screen.getByRole('tab', { name: /manual transcript/i }));
    await user.type(screen.getByLabelText(/lecture title/i), 'Eigenvalues Manual Lecture');
    await user.type(screen.getByLabelText(/or new course \/ project name/i), 'Offline Course');
    await user.selectOptions(screen.getByLabelText(/lecture language/i), 'hinglish');
    await user.type(
      screen.getByLabelText(/paste transcript content/i),
      'Av = lambda v explained in Hinglish.',
    );
    await user.click(screen.getByRole('button', { name: /create lecture & open workspace/i }));

    await waitFor(() => expect(capturedBody).toBeDefined());
    expect(capturedBody!['title']).toBe('Eigenvalues Manual Lecture');
    expect(capturedBody!['new_project_title']).toBe('Offline Course');
    expect(capturedBody!['language']).toBe('hinglish');
    expect(await screen.findByText('Manual Transcript')).toBeInTheDocument();
  });
});

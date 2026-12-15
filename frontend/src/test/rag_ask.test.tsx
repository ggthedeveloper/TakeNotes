import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { LibraryAssistantPage } from '@/pages/LibraryAssistantPage';
import { useAuthStore } from '@/stores/authStore';

const mockListProjects = vi.fn();
const mockListConversations = vi.fn();
const mockCreateConversation = vi.fn();
const mockGetConversation = vi.fn();
const mockUpdateConversation = vi.fn();
const mockDeleteConversation = vi.fn();
const mockSendMessage = vi.fn();

vi.mock('@/services/projectService', () => ({
  projectService: {
    list: (...args: unknown[]) => mockListProjects(...args),
  },
}));

vi.mock('@/services/ragService', () => ({
  ragService: {
    listConversations: (...args: unknown[]) => mockListConversations(...args),
    createConversation: (...args: unknown[]) => mockCreateConversation(...args),
    getConversation: (...args: unknown[]) => mockGetConversation(...args),
    updateConversation: (...args: unknown[]) => mockUpdateConversation(...args),
    deleteConversation: (...args: unknown[]) => mockDeleteConversation(...args),
    sendMessage: (...args: unknown[]) => mockSendMessage(...args),
  },
}));

vi.mock('@/services/authService', () => ({
  authService: {
    me: vi.fn().mockResolvedValue({
      id: 'user-1',
      name: 'Ada Lovelace',
      email: 'ada@example.com',
      is_active: true,
      preferred_language: 'en',
      onboarding_status: 'completed',
      onboarding_step: 4,
      onboarding_completed_at: null,
      created_at: '2026-12-01T00:00:00Z',
      updated_at: '2026-12-01T00:00:00Z',
    }),
  },
}));

function renderLibraryPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/library']}>
        <Routes>
          <Route path="/library" element={<LibraryAssistantPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('Phase RAG-6 Multi-Turn Ask My Library UI', () => {
  const baseConv = {
    id: 'conv-1',
    title: 'Deadlock Discussion',
    description: null,
    status: 'active',
    archived_at: null,
    course_ids: [],
    lecture_ids: [],
    summary_text: null,
    created_at: '2026-12-14T10:00:00Z',
    updated_at: '2026-12-14T10:00:00Z',
  };

  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({
      token: 'test-token',
      user: {
        id: 'user-1',
        name: 'Ada Lovelace',
        email: 'ada@example.com',
        is_active: true,
        preferred_language: 'en',
        onboarding_status: 'completed',
        onboarding_step: 4,
        onboarding_completed_at: null,
        created_at: '2026-12-01T00:00:00Z',
        updated_at: '2026-12-01T00:00:00Z',
      },
    });
    mockListProjects.mockResolvedValue({
      items: [{ id: 'proj-1', title: 'Operating Systems', status: 'ready' }],
      total: 1,
      limit: 50,
      offset: 0,
    });
    mockListConversations.mockResolvedValue({
      items: [baseConv],
      total: 1,
      limit: 50,
      offset: 0,
    });
    mockCreateConversation.mockResolvedValue(baseConv);
    mockUpdateConversation.mockResolvedValue({ ...baseConv, title: 'Renamed Topic' });
    mockDeleteConversation.mockResolvedValue(undefined);
    mockGetConversation.mockResolvedValue({
      conversation: baseConv,
      messages: [
        {
          id: 'm-1',
          conversation_id: 'conv-1',
          sequence_number: 1,
          role: 'user',
          content: 'Explain deadlock.',
          grounded_claims: [],
          explanatory_notes: '',
          insufficient_evidence: false,
          missing_information: null,
          verification_status: 'verified',
          status: 'completed',
          provider: null,
          model: null,
          is_external_provider: false,
          citations: [],
          created_at: '2026-12-14T10:00:00Z',
        },
        {
          id: 'm-2',
          conversation_id: 'conv-1',
          sequence_number: 2,
          role: 'assistant',
          content: 'Deadlock requires circular wait [E1].',
          grounded_claims: [
            { statement: 'Deadlock requires circular wait [E1].', citation_ids: ['E1'] },
          ],
          explanatory_notes: 'Synthesized locally from 1 verified passage(s).',
          insufficient_evidence: false,
          missing_information: null,
          verification_status: 'verified',
          status: 'completed',
          provider: 'mock',
          model: 'mock-lecture-v1',
          is_external_provider: false,
          citations: [
            {
              id: 'cit-1',
              citation_id: 'E1',
              citation_origin: 'current_retrieval',
              source_id: 'src-1',
              source_available: true,
              chunk_id: 'chunk-1',
              chunk_key: 'lec-1:rag_chunk_v1:1',
              course_id: 'proj-1',
              course_name: 'Operating Systems',
              lecture_id: 'lec-1',
              lecture_title: 'Deadlock Conditions',
              timestamp_label: '00:00:10-00:00:35',
              start_time: 10,
              end_time: 35,
              start_char_offset: 0,
              end_char_offset: 36,
              transcript_excerpt: 'Deadlock requires circular wait.',
            },
          ],
          created_at: '2026-12-14T10:00:01Z',
        },
      ],
      total_messages: 2,
    });
    mockSendMessage.mockResolvedValue({
      conversation: baseConv,
      user_message: {
        id: 'm-3',
        conversation_id: 'conv-1',
        sequence_number: 3,
        role: 'user',
        content: 'What are its four conditions?',
        grounded_claims: [],
        explanatory_notes: '',
        insufficient_evidence: false,
        missing_information: null,
        verification_status: 'verified',
        status: 'completed',
        provider: null,
        model: null,
        is_external_provider: false,
        citations: [],
        created_at: '2026-12-14T10:01:00Z',
      },
      assistant_message: {
        id: 'm-4',
        conversation_id: 'conv-1',
        sequence_number: 4,
        role: 'assistant',
        content: 'Four conditions include circular wait [E1].',
        grounded_claims: [
          { statement: 'Four conditions include circular wait [E1].', citation_ids: ['E1'] },
        ],
        explanatory_notes: 'Follow-up grounded answer.',
        insufficient_evidence: false,
        missing_information: null,
        verification_status: 'verified',
        status: 'completed',
        provider: 'mock',
        model: 'mock-lecture-v1',
        is_external_provider: false,
        citations: [],
        created_at: '2026-12-14T10:01:01Z',
      },
      standalone_query: 'deadlock: What are its four conditions?',
      depends_on_history: true,
      needs_clarification: false,
      history_tokens_used: 40,
      context_tokens_used: 60,
    });
  });

  it('opens conversation, inspects citation, sends follow-up, and renames/deletes', async () => {
    renderLibraryPage();

    const convBtn = await screen.findByText('Deadlock Discussion');
    fireEvent.click(convBtn);

    await waitFor(() => {
      expect(screen.getByText(/Deadlock requires circular wait \[E1\]\./i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '[E1]' }));
    expect(screen.getByText(/00:00:10-00:00:35/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Open source transcript/i })).toHaveAttribute(
      'href',
      '/sources/src-1',
    );

    const input = screen.getByLabelText(/Your Question/i);
    fireEvent.change(input, { target: { value: 'What are its four conditions?' } });
    fireEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() => {
      expect(mockSendMessage).toHaveBeenCalledWith(
        'conv-1',
        expect.objectContaining({
          query: 'What are its four conditions?',
        }),
      );
    });

    // Rename & delete confirmation flow
    fireEvent.click(screen.getByRole('button', { name: /Rename Deadlock Discussion/i }));
    fireEvent.change(screen.getByLabelText('Rename conversation'), {
      target: { value: 'Renamed Topic' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save conversation name' }));
    await waitFor(() => {
      expect(mockUpdateConversation).toHaveBeenCalledWith('conv-1', { title: 'Renamed Topic' });
    });

    fireEvent.click(screen.getByRole('button', { name: /Delete Deadlock Discussion/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }));
    await waitFor(() => {
      expect(mockDeleteConversation).toHaveBeenCalledWith('conv-1');
    });
  });

  it('updates central chat pane immediately after submitting a new question', async () => {
    mockCreateConversation.mockResolvedValueOnce({
      id: 'conv-new',
      title: 'What is Curve Number?',
      status: 'active',
      course_ids: [],
      message_count: 0,
      last_message_at: null,
      created_at: '2026-12-14T10:02:00Z',
      updated_at: '2026-12-14T10:02:00Z',
    });
    mockSendMessage.mockResolvedValueOnce({
      conversation: {
        id: 'conv-new',
        title: 'What is Curve Number?',
        status: 'active',
        course_ids: [],
        message_count: 2,
        last_message_at: '2026-12-14T10:02:01Z',
        created_at: '2026-12-14T10:02:00Z',
        updated_at: '2026-12-14T10:02:01Z',
      },
      user_message: {
        id: 'u-new',
        conversation_id: 'conv-new',
        sequence_number: 1,
        role: 'user',
        content: 'What is Curve Number?',
        grounded_claims: [],
        explanatory_notes: '',
        insufficient_evidence: false,
        missing_information: null,
        verification_status: 'verified',
        status: 'completed',
        provider: null,
        model: null,
        is_external_provider: false,
        citations: [],
        created_at: '2026-12-14T10:02:00Z',
      },
      assistant_message: {
        id: 'a-new',
        conversation_id: 'conv-new',
        sequence_number: 2,
        role: 'assistant',
        content: 'Curve Number estimates runoff [E1].',
        grounded_claims: [
          { statement: 'Curve Number estimates runoff [E1].', citation_ids: ['E1'] },
        ],
        explanatory_notes: 'Grounded reply.',
        insufficient_evidence: false,
        missing_information: null,
        verification_status: 'verified',
        status: 'completed',
        provider: 'mock',
        model: 'mock-lecture-v1',
        is_external_provider: false,
        citations: [],
        created_at: '2026-12-14T10:02:01Z',
      },
      standalone_query: 'What is Curve Number?',
      depends_on_history: false,
      needs_clarification: false,
      history_tokens_used: 0,
      context_tokens_used: 40,
    });

    renderLibraryPage();
    const input = await screen.findByLabelText(/Your Question/i);
    fireEvent.change(input, { target: { value: 'What is Curve Number?' } });
    fireEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() => {
      expect(screen.getByText('Curve Number estimates runoff [E1].')).toBeInTheDocument();
    });
    expect(screen.queryByText(/Start an academic conversation/i)).not.toBeInTheDocument();
  });
});

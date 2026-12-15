import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StudyWorkspacePage } from '@/pages/StudyWorkspacePage';
import { useAuthStore } from '@/stores/authStore';

const mockListProjects = vi.fn();
const mockListMaterials = vi.fn();
const mockListSessions = vi.fn();
const mockGenerateSummary = vi.fn();
const mockGenerateFlashcards = vi.fn();
const mockGenerateQuiz = vi.fn();
const mockGetMaterial = vi.fn();
const mockStartSession = vi.fn();
const mockSubmitResponse = vi.fn();
const mockFinishSession = vi.fn();
const mockUpdateFlashcard = vi.fn();
const mockExportMaterial = vi.fn();

vi.mock('@/services/projectService', () => ({
  projectService: {
    list: (...args: unknown[]) => mockListProjects(...args),
  },
}));

vi.mock('@/services/studyService', () => ({
  studyService: {
    listMaterials: (...args: unknown[]) => mockListMaterials(...args),
    listSessions: (...args: unknown[]) => mockListSessions(...args),
    generateSummary: (...args: unknown[]) => mockGenerateSummary(...args),
    generateFlashcards: (...args: unknown[]) => mockGenerateFlashcards(...args),
    generateQuiz: (...args: unknown[]) => mockGenerateQuiz(...args),
    getMaterial: (...args: unknown[]) => mockGetMaterial(...args),
    renameMaterial: vi.fn(),
    deleteMaterial: vi.fn(),
    updateFlashcard: (...args: unknown[]) => mockUpdateFlashcard(...args),
    deleteFlashcard: vi.fn(),
    startSession: (...args: unknown[]) => mockStartSession(...args),
    getSession: vi.fn(),
    submitSessionResponse: (...args: unknown[]) => mockSubmitResponse(...args),
    finishSession: (...args: unknown[]) => mockFinishSession(...args),
    exportMaterial: (...args: unknown[]) => mockExportMaterial(...args),
  },
}));

function renderStudyWorkspace() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/study']}>
        <Routes>
          <Route path="/study" element={<StudyWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('StudyWorkspacePage (RAG-7)', () => {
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
      items: [
        { id: 'proj-1', title: 'Linear Algebra', description: '', created_at: '', updated_at: '' },
      ],
    });
    mockListMaterials.mockResolvedValue({ items: [], total: 0 });
    mockListSessions.mockResolvedValue({ items: [], total: 0 });
  });

  it('generates a cited summary and exports it', async () => {
    mockGenerateSummary.mockResolvedValue({
      id: 'mat-sum-1',
      title: 'Eigenvalues Revision Sheet',
      material_type: 'summary',
      summary_style: 'quick_revision',
      detail_level: 'standard',
      language: 'en',
      topic: 'Eigenvalues',
      course_ids: ['proj-1'],
      lecture_ids: [],
      insufficient_evidence: false,
      missing_information: null,
      provider: 'mock',
      model: 'mock-lecture-v1',
      is_external_provider: false,
      flashcard_count: 0,
      question_count: 0,
      content: {
        overview: 'Summary of eigenvalues and eigenvectors.',
        sections: [{ heading: 'Key Points', points: ['Av = lambda v'], citation_ids: ['c1'] }],
        definitions: [{ term: 'Eigenvalue', definition: 'Scalar lambda in Av = lambda v.' }],
        key_takeaways: ['Verify det(A - lambda I) = 0'],
      },
      citations: [
        {
          citation_id: 'c1',
          course_name: 'Linear Algebra',
          lecture_title: 'Eigenvalues Lecture',
          timestamp_label: '00:10',
          excerpt: 'An eigenvector satisfies Av = lambda v.',
        },
      ],
      flashcards: [],
      quiz_questions: [],
      created_at: '2026-12-14T00:00:00Z',
      updated_at: '2026-12-14T00:00:00Z',
    });
    mockExportMaterial.mockResolvedValue(undefined);

    renderStudyWorkspace();

    fireEvent.change(screen.getByLabelText(/Topic \/ Focus/i), {
      target: { value: 'Eigenvalues' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Generate Summary/i }));

    await waitFor(() => {
      expect(screen.getByText(/Summary of eigenvalues and eigenvectors\./i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Eigenvalues Lecture @ 00:10/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /^pdf$/i }));
    await waitFor(() => {
      expect(mockExportMaterial).toHaveBeenCalledWith('mat-sum-1', 'pdf');
    });
  });

  it('supports Flashcard Studio reveal and marking known', async () => {
    mockGenerateFlashcards.mockResolvedValue({
      id: 'mat-fc-1',
      title: 'LA Flashcards',
      material_type: 'flashcards',
      summary_style: null,
      detail_level: 'standard',
      language: 'en',
      topic: 'Eigenvalues',
      course_ids: [],
      lecture_ids: [],
      insufficient_evidence: false,
      missing_information: null,
      provider: 'mock',
      model: 'mock-lecture-v1',
      is_external_provider: false,
      flashcard_count: 1,
      question_count: 0,
      content: {},
      citations: [],
      flashcards: [
        {
          id: 'card-1',
          material_id: 'mat-fc-1',
          card_type: 'qa',
          prompt: 'What is an eigenvector?',
          answer: 'A nonzero vector scaled by A.',
          explanation: 'Satisfies Av = lambda v.',
          topic: 'Eigenvalues',
          difficulty: 'medium',
          course_name: 'Linear Algebra',
          lecture_title: 'Eigenvalues Lecture',
          citations: [
            {
              citation_id: 'c1',
              course_name: 'Linear Algebra',
              lecture_title: 'Eigenvalues Lecture',
              timestamp_label: '00:10',
              excerpt: 'Satisfies Av = lambda v.',
            },
          ],
          mastery_status: 'new',
          is_bookmarked: false,
          sequence_number: 1,
          created_at: '',
          updated_at: '',
        },
      ],
      quiz_questions: [],
      created_at: '',
      updated_at: '',
    });
    mockUpdateFlashcard.mockResolvedValue({
      id: 'card-1',
      material_id: 'mat-fc-1',
      card_type: 'qa',
      prompt: 'What is an eigenvector?',
      answer: 'A nonzero vector scaled by A.',
      explanation: 'Satisfies Av = lambda v.',
      topic: 'Eigenvalues',
      difficulty: 'medium',
      course_name: 'Linear Algebra',
      lecture_title: 'Eigenvalues Lecture',
      citations: [],
      mastery_status: 'known',
      is_bookmarked: false,
      sequence_number: 1,
      created_at: '',
      updated_at: '',
    });

    renderStudyWorkspace();

    fireEvent.click(screen.getByRole('button', { name: /Flashcard Studio/i }));
    fireEvent.click(screen.getByRole('button', { name: /Generate Flashcard Deck/i }));

    await waitFor(() => {
      expect(screen.getByText(/What is an eigenvector\?/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/What is an eigenvector\?/i));
    expect(screen.getByText(/A nonzero vector scaled by A\./i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Mark Known/i }));
    await waitFor(() => {
      expect(mockUpdateFlashcard).toHaveBeenCalledWith('card-1', { mastery_status: 'known' });
    });
  });

  it('runs a Quiz Studio session from start to finish', async () => {
    mockGenerateQuiz.mockResolvedValue({
      id: 'mat-qz-1',
      title: 'LA Quiz',
      material_type: 'quiz',
      summary_style: null,
      detail_level: 'standard',
      language: 'en',
      topic: 'Eigenvalues',
      course_ids: [],
      lecture_ids: [],
      insufficient_evidence: false,
      missing_information: null,
      provider: 'mock',
      model: 'mock-lecture-v1',
      is_external_provider: false,
      flashcard_count: 0,
      question_count: 1,
      content: {},
      citations: [],
      flashcards: [],
      quiz_questions: [
        {
          id: 'q-1',
          material_id: 'mat-qz-1',
          question_type: 'true_false',
          question_text: 'An eigenvector is nonzero.',
          options: ['True', 'False'],
          correct_answer: 'True',
          expected_concepts: [],
          explanation: 'By definition.',
          difficulty: 'easy',
          topic: 'Eigenvalues',
          citations: [],
          sequence_number: 1,
          created_at: '',
          updated_at: '',
        },
      ],
      created_at: '',
      updated_at: '',
    });
    mockStartSession.mockResolvedValue({
      id: 'sess-1',
      material_id: 'mat-qz-1',
      session_type: 'quiz',
      status: 'in_progress',
      started_at: '',
      ended_at: null,
      attempted_count: 0,
      correct_count: 0,
      incorrect_count: 0,
      skipped_count: 0,
      score_percent: 0,
      responses: [],
      created_at: '',
      updated_at: '',
    });
    mockSubmitResponse.mockResolvedValue({
      session: {
        id: 'sess-1',
        material_id: 'mat-qz-1',
        session_type: 'quiz',
        status: 'in_progress',
        started_at: '',
        ended_at: null,
        attempted_count: 1,
        correct_count: 1,
        incorrect_count: 0,
        skipped_count: 0,
        score_percent: 100,
        responses: [
          {
            id: 'resp-1',
            session_id: 'sess-1',
            question_id: 'q-1',
            flashcard_id: null,
            submitted_answer: 'True',
            is_correct: true,
            is_skipped: false,
            score: 1,
            feedback_text: 'Correct.',
            missing_concepts: [],
            citations: [],
            grading_method: 'deterministic',
            created_at: '',
          },
        ],
        created_at: '',
        updated_at: '',
      },
      response: {
        id: 'resp-1',
        session_id: 'sess-1',
        question_id: 'q-1',
        flashcard_id: null,
        submitted_answer: 'True',
        is_correct: true,
        is_skipped: false,
        score: 1,
        feedback_text: 'Correct.',
        missing_concepts: [],
        citations: [],
        grading_method: 'deterministic',
        created_at: '',
      },
    });
    mockFinishSession.mockResolvedValue({
      id: 'sess-1',
      material_id: 'mat-qz-1',
      session_type: 'quiz',
      status: 'completed',
      started_at: '',
      ended_at: '2026-12-14T00:05:00Z',
      attempted_count: 1,
      correct_count: 1,
      incorrect_count: 0,
      skipped_count: 0,
      score_percent: 100,
      responses: [],
      created_at: '',
      updated_at: '',
    });

    renderStudyWorkspace();

    fireEvent.click(screen.getByRole('button', { name: /Quiz Studio/i }));
    fireEvent.click(screen.getByRole('button', { name: /Generate Practice Quiz/i }));

    await waitFor(() => {
      expect(screen.getByText(/An eigenvector is nonzero\./i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Start Quiz Session/i }));
    await waitFor(() => {
      expect(mockStartSession).toHaveBeenCalledWith('mat-qz-1', 'quiz');
    });

    fireEvent.click(screen.getByLabelText('True'));
    fireEvent.click(screen.getByRole('button', { name: /Submit Answer/i }));
    await waitFor(() => {
      expect(screen.getByText(/Correct \(100%\)/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Finish & View Results/i }));
    await waitFor(() => {
      expect(mockFinishSession).toHaveBeenCalledWith('sess-1');
    });
  });
});

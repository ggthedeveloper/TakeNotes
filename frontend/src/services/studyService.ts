import { API_BASE_URL, ApiClientError, apiRequest } from '@/services/apiClient';
import { useAuthStore } from '@/stores/authStore';

export type SummaryStyle =
  | 'quick_revision'
  | 'detailed'
  | 'exam_oriented'
  | 'topic_wise'
  | 'definitions'
  | 'formulas'
  | 'key_concepts'
  | 'comparison'
  | 'chapter_wise';

export type DetailLevel = 'concise' | 'standard' | 'deep';
export type FlashcardType =
  'definition' | 'concept' | 'qa' | 'comparison' | 'formula' | 'true_false' | 'fill_blank';
export type QuizQuestionType =
  'mcq' | 'multi_select' | 'true_false' | 'fill_blank' | 'short_answer';
export type DifficultyLevel = 'easy' | 'medium' | 'hard' | 'mixed';
export type MasteryStatus = 'new' | 'known' | 'difficult';
export type StudyExportFormat = 'pdf' | 'html' | 'markdown' | 'txt' | 'csv' | 'json';

export interface StudyCitation {
  citation_id: string;
  source_id?: string | null;
  course_id?: string | null;
  course_name?: string | null;
  lecture_id?: string | null;
  lecture_title?: string | null;
  timestamp_label?: string | null;
  excerpt?: string;
}

export interface StudyFlashcard {
  id: string;
  material_id: string;
  card_type: string;
  prompt: string;
  answer: string;
  explanation: string;
  topic: string | null;
  difficulty: string;
  course_name: string | null;
  lecture_title: string | null;
  citations: StudyCitation[];
  mastery_status: MasteryStatus;
  is_bookmarked: boolean;
  sequence_number: number;
  created_at: string;
  updated_at: string;
}

export type QuizOption = string | { id: string; text: string };

export interface StudyQuizQuestion {
  id: string;
  material_id: string;
  question_type: QuizQuestionType;
  question_text: string;
  options: QuizOption[];
  correct_answer: unknown;
  expected_concepts: string[];
  explanation: string;
  difficulty: string;
  topic: string | null;
  citations: StudyCitation[];
  sequence_number: number;
  created_at: string;
  updated_at: string;
}

export interface StudySummarySection {
  heading: string;
  points: string[];
  citation_ids: string[];
}

export interface StudySummaryContent {
  overview?: string;
  sections?: StudySummarySection[];
  definitions?: Array<{ term: string; definition: string; citation_ids?: string[] }>;
  key_takeaways?: string[];
}

export interface StudyMaterialSummary {
  id: string;
  title: string;
  material_type: 'summary' | 'flashcards' | 'quiz';
  summary_style: SummaryStyle | null;
  detail_level: DetailLevel;
  language: string;
  topic: string | null;
  course_ids: string[];
  lecture_ids: string[];
  insufficient_evidence: boolean;
  missing_information: string | null;
  provider: string;
  model: string;
  is_external_provider: boolean;
  flashcard_count: number;
  question_count: number;
  created_at: string;
  updated_at: string;
}

export interface StudyMaterialDetail extends StudyMaterialSummary {
  content: StudySummaryContent & Record<string, unknown>;
  citations: StudyCitation[];
  flashcards: StudyFlashcard[];
  quiz_questions: StudyQuizQuestion[];
}

export interface StudySessionAnswer {
  id: string;
  session_id: string;
  question_id: string | null;
  flashcard_id: string | null;
  submitted_answer: unknown;
  is_correct: boolean | null;
  is_skipped: boolean;
  score: number;
  feedback_text: string;
  missing_concepts: string[];
  citations: StudyCitation[];
  grading_method: string;
  created_at: string;
}

export interface StudySession {
  id: string;
  material_id: string;
  session_type: 'flashcard' | 'quiz';
  status: 'in_progress' | 'completed';
  started_at: string;
  ended_at: string | null;
  attempted_count: number;
  correct_count: number;
  incorrect_count: number;
  skipped_count: number;
  score_percent: number;
  responses: StudySessionAnswer[];
  created_at: string;
  updated_at: string;
}

export interface GenerateSummaryPayload {
  title?: string;
  style: SummaryStyle;
  detail_level: DetailLevel;
  language: string;
  topic?: string;
  course_ids?: string[];
  lecture_ids?: string[];
  allow_external_transmission?: boolean;
}

export interface GenerateFlashcardsPayload {
  title?: string;
  card_type: FlashcardType;
  count: number;
  difficulty: DifficultyLevel;
  language: string;
  topic?: string;
  course_ids?: string[];
  lecture_ids?: string[];
  allow_external_transmission?: boolean;
}

export interface GenerateQuizPayload {
  title?: string;
  question_types: QuizQuestionType[];
  count: number;
  difficulty: DifficultyLevel;
  language: string;
  topic?: string;
  course_ids?: string[];
  lecture_ids?: string[];
  allow_external_transmission?: boolean;
}

export const studyService = {
  generateSummary(payload: GenerateSummaryPayload): Promise<StudyMaterialDetail> {
    return apiRequest<StudyMaterialDetail>('/study/summaries/generate', {
      method: 'POST',
      body: payload,
    });
  },

  generateFlashcards(payload: GenerateFlashcardsPayload): Promise<StudyMaterialDetail> {
    return apiRequest<StudyMaterialDetail>('/study/flashcards/generate', {
      method: 'POST',
      body: payload,
    });
  },

  generateQuiz(payload: GenerateQuizPayload): Promise<StudyMaterialDetail> {
    return apiRequest<StudyMaterialDetail>('/study/quizzes/generate', {
      method: 'POST',
      body: payload,
    });
  },

  listMaterials(
    materialType?: string,
    limit = 50,
    offset = 0,
  ): Promise<{ items: StudyMaterialSummary[]; total: number }> {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (materialType && materialType !== 'all') {
      params.set('material_type', materialType);
    }
    return apiRequest(`/study/materials?${params.toString()}`);
  },

  getMaterial(materialId: string): Promise<StudyMaterialDetail> {
    return apiRequest(`/study/materials/${materialId}`);
  },

  renameMaterial(materialId: string, title: string): Promise<StudyMaterialDetail> {
    return apiRequest(`/study/materials/${materialId}`, {
      method: 'PATCH',
      body: { title },
    });
  },

  deleteMaterial(materialId: string): Promise<void> {
    return apiRequest(`/study/materials/${materialId}`, {
      method: 'DELETE',
    });
  },

  updateFlashcard(
    flashcardId: string,
    payload: {
      prompt?: string;
      answer?: string;
      mastery_status?: MasteryStatus;
      is_bookmarked?: boolean;
    },
  ): Promise<StudyFlashcard> {
    return apiRequest(`/study/flashcards/${flashcardId}`, {
      method: 'PATCH',
      body: payload,
    });
  },

  deleteFlashcard(flashcardId: string): Promise<void> {
    return apiRequest(`/study/flashcards/${flashcardId}`, {
      method: 'DELETE',
    });
  },

  startSession(
    materialId: string,
    sessionType: 'flashcard' | 'quiz' = 'quiz',
  ): Promise<StudySession> {
    return apiRequest('/study/sessions', {
      method: 'POST',
      body: { material_id: materialId, session_type: sessionType },
    });
  },

  listSessions(limit = 30, offset = 0): Promise<{ items: StudySession[]; total: number }> {
    return apiRequest(`/study/sessions?limit=${limit}&offset=${offset}`);
  },

  getSession(sessionId: string): Promise<StudySession> {
    return apiRequest(`/study/sessions/${sessionId}`);
  },

  submitSessionResponse(
    sessionId: string,
    payload: {
      question_id: string;
      submitted_answer?: unknown;
      skip?: boolean;
      allow_external_transmission?: boolean;
    },
  ): Promise<{ session: StudySession; response: StudySessionAnswer }> {
    return apiRequest(`/study/sessions/${sessionId}/responses`, {
      method: 'POST',
      body: payload,
    });
  },

  finishSession(sessionId: string): Promise<StudySession> {
    return apiRequest(`/study/sessions/${sessionId}/finish`, {
      method: 'POST',
    });
  },

  async exportMaterial(materialId: string, format: StudyExportFormat): Promise<void> {
    const token = useAuthStore.getState().token;
    const headers = new Headers();
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    const response = await fetch(
      `${API_BASE_URL}/study/materials/${materialId}/export?format=${encodeURIComponent(format)}`,
      { headers },
    );
    if (!response.ok) {
      throw new ApiClientError('Failed to export study material.', response.status, 'export_error');
    }
    const blob = await response.blob();
    const disposition = response.headers.get('content-disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const ext = format === 'markdown' ? 'md' : format;
    const filename = match?.[1] || `study_material_${materialId}.${ext}`;
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};

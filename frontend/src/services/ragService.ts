import { apiRequest } from '@/services/apiClient';

export interface RAGCitation {
  id?: string;
  citation_id: string;
  citation_origin?: string;
  chunk_id: string | null;
  chunk_key: string;
  source_id: string | null;
  source_available?: boolean;
  course_id: string | null;
  course_name: string | null;
  lecture_id: string | null;
  lecture_title: string;
  timestamp_label: string;
  start_time: number;
  end_time: number;
  start_char_offset: number;
  end_char_offset: number;
  transcript_text?: string;
  transcript_excerpt?: string;
}

export interface RAGGroundedClaim {
  statement: string;
  citation_ids: string[];
}

export interface RAGAskRequest {
  query: string;
  mode?: 'hybrid' | 'semantic' | 'lexical';
  top_k?: number;
  course_ids?: string[];
  lecture_ids?: string[];
  allow_external_transmission?: boolean;
}

export interface RAGAskResponse {
  query: string;
  normalized_query: string;
  detected_language: string;
  answer_text: string;
  grounded_claims: RAGGroundedClaim[];
  explanatory_notes: string;
  citations: RAGCitation[];
  insufficient_evidence: boolean;
  missing_information: string | null;
  conflicting_evidence_notes: string | null;
  verification_status: string;
  invalid_citations_removed: string[];
  provider: string;
  model: string;
  is_external_provider: boolean;
  generation_ms: number;
}

export interface RAGConversationSummary {
  id: string;
  title: string;
  description: string | null;
  status: 'active' | 'archived' | string;
  archived_at: string | null;
  course_ids: string[];
  lecture_ids: string[];
  summary_text: string | null;
  created_at: string;
  updated_at: string;
}

export interface RAGConversationListResponse {
  items: RAGConversationSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface RAGConversationMessage {
  id: string;
  conversation_id: string;
  sequence_number: number;
  role: 'user' | 'assistant' | string;
  content: string;
  grounded_claims: RAGGroundedClaim[];
  explanatory_notes: string;
  insufficient_evidence: boolean;
  missing_information: string | null;
  verification_status: string;
  status: string;
  provider: string | null;
  model: string | null;
  is_external_provider: boolean;
  citations: RAGCitation[];
  created_at: string;
}

export interface RAGConversationDetailResponse {
  conversation: RAGConversationSummary;
  messages: RAGConversationMessage[];
  total_messages: number;
}

export interface RAGConversationTurnResponse {
  conversation: RAGConversationSummary;
  user_message: RAGConversationMessage;
  assistant_message: RAGConversationMessage;
  standalone_query: string;
  depends_on_history: boolean;
  needs_clarification: boolean;
  history_tokens_used: number;
  context_tokens_used: number;
}

export const ragService = {
  ask(payload: RAGAskRequest): Promise<RAGAskResponse> {
    return apiRequest<RAGAskResponse>('/rag/ask', {
      method: 'POST',
      body: payload,
    });
  },

  listConversations(params?: {
    limit?: number;
    offset?: number;
    include_archived?: boolean;
    search?: string;
  }): Promise<RAGConversationListResponse> {
    const qs = new URLSearchParams();
    if (params?.limit) qs.set('limit', String(params.limit));
    if (params?.offset) qs.set('offset', String(params.offset));
    if (params?.include_archived) qs.set('include_archived', 'true');
    if (params?.search) qs.set('search', params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return apiRequest<RAGConversationListResponse>(`/rag/conversations${suffix}`);
  },

  createConversation(payload: {
    title?: string;
    course_ids?: string[];
    lecture_ids?: string[];
  }): Promise<RAGConversationSummary> {
    return apiRequest<RAGConversationSummary>('/rag/conversations', {
      method: 'POST',
      body: payload,
    });
  },

  getConversation(conversationId: string): Promise<RAGConversationDetailResponse> {
    return apiRequest<RAGConversationDetailResponse>(`/rag/conversations/${conversationId}`);
  },

  updateConversation(
    conversationId: string,
    payload: {
      title?: string;
      status?: 'active' | 'archived';
      course_ids?: string[];
      lecture_ids?: string[];
    },
  ): Promise<RAGConversationSummary> {
    return apiRequest<RAGConversationSummary>(`/rag/conversations/${conversationId}`, {
      method: 'PATCH',
      body: payload,
    });
  },

  deleteConversation(conversationId: string): Promise<void> {
    return apiRequest<void>(`/rag/conversations/${conversationId}`, {
      method: 'DELETE',
    });
  },

  sendMessage(
    conversationId: string,
    payload: {
      query: string;
      mode?: 'hybrid' | 'semantic' | 'lexical';
      top_k?: number;
      course_ids?: string[];
      lecture_ids?: string[];
      allow_external_transmission?: boolean;
    },
  ): Promise<RAGConversationTurnResponse> {
    return apiRequest<RAGConversationTurnResponse>(
      `/rag/conversations/${conversationId}/messages`,
      {
        method: 'POST',
        body: payload,
      },
    );
  },
};

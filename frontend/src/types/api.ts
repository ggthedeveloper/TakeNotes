export type OnboardingStatus = 'not_started' | 'in_progress' | 'skipped' | 'completed';
export type PreferredLanguage = 'en' | 'hi' | 'hinglish';

export interface User {
  id: string;
  name: string;
  email: string;
  is_active: boolean;
  preferred_language?: PreferredLanguage;
  onboarding_status?: OnboardingStatus;
  onboarding_step?: number;
  onboarding_completed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface OnboardingState {
  status: OnboardingStatus;
  current_step: number;
  preferred_language: PreferredLanguage;
  completed_at: string | null;
  has_projects: boolean;
  has_demo_project: boolean;
}

export interface OnboardingUpdatePayload {
  status: OnboardingStatus;
  current_step: number;
  preferred_language?: PreferredLanguage;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  name: string;
  email: string;
  password: string;
}

export interface UpdateProfilePayload {
  name?: string;
  preferred_language?: PreferredLanguage;
}

export interface Project {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  status: string;
  source_type: string | null;
  source_url: string | null;
  is_demo?: boolean;
  demo_key?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectCreatePayload {
  title: string;
  description?: string;
  source_type?: string;
  source_url?: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ProviderStatus {
  name: string;
  display_name: string;
  capabilities: string[];
  requires_api_key: boolean;
  env_var_name: string | null;
  is_implemented: boolean;
  is_configured: boolean;
  has_api_key?: boolean;
  connection_tested?: boolean;
  is_live_ai?: boolean;
  is_active_for_user?: boolean;
  default_model: string;
  selected_model?: string | null;
  supported_models: string[];
  supports_manual_model?: boolean;
  credential_source?: 'keychain' | 'environment' | 'none' | 'not_required' | string;
  last_test_status?: 'not_tested' | 'passed' | 'failed' | string;
  last_test_message?: string | null;
  last_tested_at?: string | null;
  ollama_base_url?: string | null;
  allow_remote_url?: boolean;
  keychain_status_error?: string | null;
  cost_warning?: string | null;
  notes: string;
}

export interface ProvidersResponse {
  default_provider: string;
  default_model: string;
  active_provider?: string;
  active_model?: string;
  has_live_ai_provider?: boolean;
  keychain_available?: boolean;
  keychain_message?: string | null;
  providers: ProviderStatus[];
}

export interface ProviderConfigurePayload {
  api_key?: string;
  selected_model?: string;
  ollama_base_url?: string;
  allow_remote_url?: boolean;
}

export interface ProviderTestResponse {
  provider: string;
  model: string;
  status: 'passed' | 'failed' | string;
  tested_at: string;
  message: string;
  is_external_request: boolean;
}

export interface DemoLectureSummary {
  id: string;
  title: string;
  playlist_position: number;
  duration_seconds: number | null;
  analysis_id: string | null;
  notes_document_id: string | null;
}

export interface DemoWorkspaceResponse {
  initialized: boolean;
  is_demo_fixture: boolean;
  disclaimer: string;
  project: Project | null;
  source_id: string | null;
  playlist_analysis_id: string | null;
  combined_notes_document_id: string | null;
  lectures: DemoLectureSummary[];
  seeded_at: string | null;
}

export interface DemoSessionResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  demo: DemoWorkspaceResponse;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  redis: {
    enabled: boolean;
    status: string;
    detail: string;
  };
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
}

export type YouTubeDetectedType = 'video' | 'playlist' | 'video_and_playlist';

export interface LecturePreviewItem {
  youtube_video_id: string;
  title: string;
  description: string | null;
  channel_name: string | null;
  channel_id: string | null;
  thumbnail_url: string | null;
  duration_seconds: number | null;
  published_at: string | null;
  original_url: string;
  playlist_position: number;
  availability_status: string;
}

export interface SourcePreviewResponse {
  detected_type: YouTubeDetectedType;
  canonical_url: string;
  youtube_video_id: string | null;
  youtube_playlist_id: string | null;
  title: string;
  description: string | null;
  channel_name: string | null;
  channel_id: string | null;
  thumbnail_url: string | null;
  total_videos: number;
  videos: LecturePreviewItem[];
}

export interface SourceCreatePayload {
  url: string;
  project_id?: string;
  include_playlist?: boolean;
  selected_video_ids?: string[];
}

export interface ManualSourceCreatePayload {
  title: string;
  description?: string;
  project_id?: string;
  new_project_title?: string;
  language: string;
  transcript_text: string;
  transcript_format: 'auto' | 'srt' | 'vtt' | 'text';
}

export interface ManualSourceUploadPayload {
  title: string;
  description?: string;
  project_id?: string;
  new_project_title?: string;
  language: string;
  transcript_format: 'auto' | 'srt' | 'vtt' | 'text' | 'pdf';
  file: File;
}

export interface Lecture {
  id: string;
  source_id: string;
  youtube_video_id: string;
  title: string;
  description: string | null;
  channel_name: string | null;
  channel_id: string | null;
  duration_seconds: number | null;
  published_at: string | null;
  original_url: string;
  playlist_position: number;
  thumbnail_url: string | null;
  availability_status: string;
  processing_status: string;
  is_selected: boolean;
  has_transcript: boolean;
  has_uploaded_audio: boolean;
  created_at: string;
  updated_at: string;
}

export interface SourceSummary {
  id: string;
  project_id: string | null;
  user_id: string;
  source_type: string;
  source_url: string;
  original_url: string;
  youtube_video_id: string | null;
  youtube_playlist_id: string | null;
  title: string;
  description: string | null;
  channel_name: string | null;
  channel_id: string | null;
  thumbnail_url: string | null;
  total_videos: number;
  file_sha256?: string | null;
  document_filename?: string | null;
  page_count?: number | null;
  duplicate_status?: string | null;
  duplicate_source_ids?: string[];
  near_duplicate_source_ids?: string[];
  ingestion_warnings?: string[];
  created_at: string;
  updated_at: string;
}

export interface SourceDetail extends SourceSummary {
  lectures: Lecture[];
}

export interface TranscriptSegment {
  id: string;
  sequence_number: number;
  start_time: number;
  end_time: number;
  text: string;
}

export interface Transcript {
  id: string;
  lecture_id: string;
  language: string;
  original_language: string | null;
  source_method: string;
  full_text: string;
  status: string;
  failure_reason: string | null;
  created_at: string;
  updated_at: string;
  segments: TranscriptSegment[];
}

export interface ProcessingJob {
  id: string;
  user_id: string;
  source_id: string | null;
  lecture_id: string | null;
  job_type: string;
  status: string;
  progress: number;
  attempts: number;
  max_attempts: number;
  execution_mode: string;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export type EvidenceOrigin =
  'transcript_supported' | 'ai_reconstructed' | 'supplementary_ai' | 'uncertain';

export interface AnalysisSourceReference {
  transcript_segment_ids: string[];
  start_time: number;
  end_time: number;
  source_text: string;
}

export interface AnalysisTopic {
  topic_id: string;
  title: string;
  description: string;
  subtopics: string[];
  sequence_number: number;
  start_time: number;
  end_time: number;
  concept_ids: string[];
  source_references: AnalysisSourceReference[];
}

export interface AnalysisConcept {
  concept_id: string;
  title: string;
  definition: string;
  detailed_explanation: string;
  importance: string;
  sequence_number: number;
  prerequisites: string[];
  related_concepts: string[];
  evidence_origin: EvidenceOrigin;
  source_references: AnalysisSourceReference[];
}

export interface AnalysisDefinition {
  definition_id: string;
  term: string;
  definition: string;
  context: string;
  sequence_number: number;
  evidence_origin: EvidenceOrigin;
  source_references: AnalysisSourceReference[];
}

export interface AnalysisExample {
  example_id: string;
  title: string;
  problem_statement: string;
  solution_steps: string[];
  final_answer: string | null;
  example_type: string;
  is_professor_provided: boolean;
  sequence_number: number;
  evidence_origin: EvidenceOrigin;
  source_references: AnalysisSourceReference[];
}

export interface AnalysisEquation {
  equation_id: string;
  description: string;
  latex_expression: string;
  variables: Record<string, string>;
  units: Record<string, string>;
  derivation_steps: string[];
  numerical_substitutions: string[];
  final_result: string | null;
  is_uncertain: boolean;
  uncertainty_note: string | null;
  sequence_number: number;
  evidence_origin: EvidenceOrigin;
  source_references: AnalysisSourceReference[];
}

export interface AnalysisComparison {
  comparison_id: string;
  title: string;
  compared_items: string[];
  criteria: Array<Record<string, string>>;
  summary: string;
  sequence_number: number;
  evidence_origin: EvidenceOrigin;
  source_references: AnalysisSourceReference[];
}

export interface AnalysisImportantPoint {
  point_id: string;
  category: string;
  statement: string;
  sequence_number: number;
  evidence_origin: EvidenceOrigin;
  source_references: AnalysisSourceReference[];
}

export interface TeachingSequenceStep {
  step_number: number;
  stage_type: string;
  title: string;
  summary: string;
  start_time: number;
  end_time: number;
  referenced_ids: string[];
  source_references: AnalysisSourceReference[];
}

export interface QualityReport {
  transcript_coverage: number;
  covered_segment_count: number;
  total_segment_count: number;
  unsupported_claims: string[];
  missing_sections: string[];
  uncertain_extractions: string[];
  invalid_reference_count: number;
  schema_validation_status: 'valid' | 'valid_with_warnings' | 'invalid';
}

export interface LectureUnderstanding {
  lecture_id: string;
  lecture_title: string;
  detected_language: string;
  output_language: string;
  subject: string;
  main_topic: string;
  overview: string;
  learning_objectives: string[];
  topic_sequence: AnalysisTopic[];
  teaching_sequence: TeachingSequenceStep[];
  concepts: AnalysisConcept[];
  definitions: AnalysisDefinition[];
  examples: AnalysisExample[];
  equations: AnalysisEquation[];
  comparisons: AnalysisComparison[];
  important_points: AnalysisImportantPoint[];
  conclusion: string;
  source_coverage: number;
  quality_report: QualityReport;
}

export interface LectureAnalysis {
  id: string;
  lecture_id: string;
  user_id: string;
  provider: string;
  model: string;
  output_language: string;
  analysis_depth: string;
  analysis_version: number;
  status: string;
  config_metadata: Record<string, unknown>;
  structured_output: LectureUnderstanding | null;
  token_usage: Record<string, number>;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface LectureAnalysisStartResponse {
  analysis: LectureAnalysis;
  job: ProcessingJob;
}

export interface LectureAnalyzePayload {
  provider?: string;
  model?: string;
  output_language?: 'en' | 'hi' | 'hinglish';
  analysis_depth?: 'concise' | 'standard' | 'deep';
  max_chunk_tokens?: number;
  overlap_tokens?: number;
  max_retries?: number;
}

export interface PlaylistUnderstanding {
  source_id: string;
  playlist_title: string;
  output_language: string;
  subject_overview: string;
  lecture_summaries: Array<{
    lecture_id: string;
    lecture_title: string;
    playlist_position: number;
    main_topic: string;
    topics: string[];
    concept_titles: string[];
  }>;
  combined_topic_sequence: Array<{
    sequence_number: number;
    lecture_id: string;
    lecture_title: string;
    topic_title: string;
    description: string;
    start_time: number;
    end_time: number;
  }>;
  repeated_concepts: Array<{
    concept_title: string;
    lecture_ids: string[];
    lecture_titles: string[];
    occurrence_count: number;
  }>;
  cross_lecture_relationships: Array<{
    from_lecture_id: string;
    from_lecture_title: string;
    to_lecture_id: string;
    to_lecture_title: string;
    relationship_type: string;
    shared_concepts: string[];
    evidence_note: string;
  }>;
  prerequisite_graph: Array<Record<string, string>>;
}

export interface PlaylistAnalysis {
  id: string;
  source_id: string;
  user_id: string;
  provider: string;
  model: string;
  output_language: string;
  analysis_version: number;
  status: string;
  structured_output: PlaylistUnderstanding | null;
  token_usage: Record<string, number>;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface PlaylistAnalysisStartResponse {
  analysis: PlaylistAnalysis;
  job: ProcessingJob;
}

export interface PlaylistAnalyzePayload {
  provider?: string;
  model?: string;
  output_language?: 'en' | 'hi' | 'hinglish';
}

// ---- Phase 4: Intelligent Notes Generation & Editing ----

export type NotesGenerationMode =
  'professor' | 'detailed' | 'beginner' | 'exam' | 'revision' | 'custom';

export type NotesContentBlockType =
  | 'heading'
  | 'paragraph'
  | 'bullet_list'
  | 'numbered_list'
  | 'definition'
  | 'equation'
  | 'derivation'
  | 'example'
  | 'solved_problem'
  | 'comparison_table'
  | 'diagram_spec'
  | 'professor_observation'
  | 'callout'
  | 'summary_box'
  | 'revision_flashcard';

export type NotesVerificationStatus = 'unverified' | 'verified' | 'incomplete' | 'conflict';

export interface CustomGenerationOptions {
  tone?: 'academic' | 'conversational' | 'concise' | 'exam_focused';
  depth?: 'brief' | 'standard' | 'comprehensive';
  include_analogies?: boolean;
  include_derivations?: boolean;
  include_examples?: boolean;
  include_solved_problems?: boolean;
  include_diagrams?: boolean;
  include_flashcards?: boolean;
  focus_topics?: string[];
  custom_instructions?: string;
}

export interface NotesDiagramSpec {
  diagram_id: string;
  title: string;
  diagram_type: string;
  mermaid_code: string;
  caption: string;
  concept_labels: string[];
  is_grounded: boolean;
  source_references: AnalysisSourceReference[];
}

export interface NotesSolvedProblemData {
  problem_statement: string;
  given_data: string[];
  steps: string[];
  final_answer: string | null;
  is_professor_provided: boolean;
  verification_status: NotesVerificationStatus;
  verification_note: string | null;
}

export interface NotesContentBlock {
  block_id: string;
  block_type: NotesContentBlockType;
  title: string | null;
  text: string;
  items: string[];
  latex: string | null;
  variables: Record<string, string>;
  steps: string[];
  table_headers: string[];
  table_rows: string[][];
  diagram: NotesDiagramSpec | null;
  solved_problem: NotesSolvedProblemData | null;
  answer: string | null;
  callout_kind: string | null;
  evidence_origin: EvidenceOrigin;
  verification_status: NotesVerificationStatus | null;
  verification_note: string | null;
  source_references: AnalysisSourceReference[];
}

export interface NotesSubsection {
  subsection_id: string;
  title: string;
  sequence_number: number;
  start_time: number;
  end_time: number;
  blocks: NotesContentBlock[];
  source_references: AnalysisSourceReference[];
}

export interface NotesSection {
  section_id: string;
  title: string;
  sequence_number: number;
  lecture_id: string | null;
  lecture_title: string | null;
  topic_id: string | null;
  summary: string;
  start_time: number;
  end_time: number;
  covered_concept_ids: string[];
  covered_definition_ids: string[];
  covered_example_ids: string[];
  covered_equation_ids: string[];
  blocks: NotesContentBlock[];
  subsections: NotesSubsection[];
  source_references: AnalysisSourceReference[];
}

export interface NotesTableOfContentsItem {
  section_id: string;
  title: string;
  sequence_number: number;
  start_time: number;
  end_time: number;
  lecture_title: string | null;
}

export interface NotesFormulaSheetEntry {
  equation_id: string;
  name: string;
  latex: string;
  variables: Record<string, string>;
  conditions: string | null;
  verification_status: NotesVerificationStatus;
  source_references: AnalysisSourceReference[];
}

export interface NotesGlossaryEntry {
  definition_id: string;
  term: string;
  definition: string;
  context: string;
  source_references: AnalysisSourceReference[];
}

export interface NotesCoverageReport {
  total_concepts: number;
  covered_concepts: number;
  total_definitions: number;
  covered_definitions: number;
  total_examples: number;
  covered_examples: number;
  total_equations: number;
  covered_equations: number;
  coverage_score: number;
  missing_concept_titles: string[];
  missing_definition_terms: string[];
  missing_example_titles: string[];
  missing_equation_descriptions: string[];
  invalid_reference_count: number;
  duplicate_block_count: number;
  unverified_math_count: number;
  warnings: string[];
}

export interface LectureNotesDocumentData {
  document_id?: string | null;
  title: string;
  subtitle: string;
  generation_mode: NotesGenerationMode;
  language: 'en' | 'hi' | 'hinglish';
  scope: 'lecture' | 'playlist';
  lecture_id?: string | null;
  source_id?: string | null;
  analysis_id?: string | null;
  overview: string;
  learning_objectives: string[];
  table_of_contents: NotesTableOfContentsItem[];
  sections: NotesSection[];
  formula_sheet: NotesFormulaSheetEntry[];
  glossary: NotesGlossaryEntry[];
  exam_checklist: string[];
  quick_revision_summary: string[];
  provider: string;
  model: string;
  custom_options?: CustomGenerationOptions | null;
  coverage_report: NotesCoverageReport;
}

export interface NotesDocument {
  id: string;
  user_id: string;
  lecture_id: string | null;
  source_id: string | null;
  analysis_id: string | null;
  title: string;
  generation_mode: NotesGenerationMode;
  language: 'en' | 'hi' | 'hinglish';
  status: string;
  document_content: LectureNotesDocumentData | null;
  coverage_report: NotesCoverageReport | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface NotesDocumentVersion {
  id: string;
  document_id: string;
  version_number: number;
  change_summary: string;
  document_content: LectureNotesDocumentData;
  coverage_report: NotesCoverageReport | null;
  created_at: string;
}

export interface NotesGenerationJob {
  id: string;
  user_id: string;
  document_id: string;
  provider: string;
  model: string;
  status: string;
  progress: number;
  attempts: number;
  max_attempts: number;
  execution_mode: string;
  error_code: string | null;
  error_message: string | null;
  token_usage: Record<string, number>;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface NotesStartResponse {
  document: NotesDocument;
  job: NotesGenerationJob;
}

export interface NotesGeneratePayload {
  generation_mode: NotesGenerationMode;
  language: 'en' | 'hi' | 'hinglish';
  provider?: string;
  model?: string;
  custom_options?: CustomGenerationOptions;
  title?: string;
}

export interface NotesRegeneratePayload {
  generation_mode?: NotesGenerationMode;
  language?: 'en' | 'hi' | 'hinglish';
  provider?: string;
  model?: string;
  custom_options?: CustomGenerationOptions;
}

export interface NotesUpdatePayload {
  expected_version: number;
  title?: string;
  document_content: LectureNotesDocumentData;
  change_summary: string;
}

// ---- Phase 5: Personalized Handwriting & Handwritten Notes Rendering ----

export type HandwritingLanguage = 'en' | 'hi' | 'hinglish';
export type HandwritingPageStyle = 'ruled' | 'plain' | 'grid' | 'dotted' | 'custom';
export type HandwritingPageSize = 'A4' | 'Letter' | 'custom';
export type HandwritingPenColor =
  'blue_ballpoint' | 'black_ink' | 'red_pen' | 'green_pen' | 'custom';

export interface ReadyMadeFont {
  font_id: string;
  font_name: string;
  font_category: string;
  license_name: string;
  attribution: string;
  supported_languages: string[];
  supported_glyphs: number;
  supports_devanagari: boolean;
  supports_math_symbols: boolean;
  preview_image: string;
  is_active: boolean;
}

export interface HandwritingCoverage {
  expected_count?: number;
  extracted_count?: number;
  verified_count?: number;
  glyph_count?: number;
  coverage_ratio: number;
  missing_characters?: string[];
  supported_characters?: string[];
  sample_quality_score?: number;
  sharpness_score?: number;
  font_validated?: boolean;
  warnings?: string[];
}

export interface HandwritingProfile {
  id: string;
  user_id: string;
  profile_name: string;
  language: HandwritingLanguage;
  generation_status: string;
  glyph_coverage: HandwritingCoverage;
  current_version: number;
  is_approved: boolean;
  created_at: string;
  updated_at: string;
}

export interface HandwritingGlyph {
  id: string;
  profile_id: string;
  character: string;
  variant_index: number;
  bbox: Record<string, number>;
  confidence: number;
  is_verified: boolean;
  created_at: string;
}

export interface HandwritingProfileVersion {
  id: string;
  profile_id: string;
  version_number: number;
  glyph_coverage: HandwritingCoverage | null;
  created_at: string;
}

export interface HandwritingJob {
  id: string;
  user_id: string;
  profile_id: string | null;
  document_id: string | null;
  render_id: string | null;
  job_type: string;
  status: string;
  progress: number;
  execution_mode: string;
  error_code: string | null;
  error_message: string | null;
  result_metadata: Record<string, unknown>;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SampleUploadResponse {
  profile: HandwritingProfile;
  glyphs: HandwritingGlyph[];
  sample_quality_score: number;
  sharpness_score: number;
  missing_characters: string[];
  warnings: string[];
}

export interface ProfilePreviewResponse {
  preview_base64: string;
  missing_characters: string[];
  coverage_ratio: number;
  warnings: string[];
}

export interface HandwritingRenderConfig {
  font_id: string;
  profile_id?: string | null;
  page_style: HandwritingPageStyle;
  page_size: HandwritingPageSize;
  orientation: 'portrait' | 'landscape';
  custom_width_mm?: number;
  custom_height_mm?: number;
  pen_color: HandwritingPenColor;
  custom_pen_hex?: string;
  heading_color_hex?: string;
  highlight_color_hex?: string;
  font_size: number;
  line_spacing: number;
  letter_spacing: number;
  word_spacing: number;
  left_margin_px: number;
  right_margin_px: number;
  top_margin_px: number;
  bottom_margin_px: number;
  natural_variation_enabled: boolean;
  baseline_variation: number;
  rotation_jitter_deg: number;
  ink_density: number;
  underline_headings: boolean;
  highlight_definitions: boolean;
  hand_drawn_diagrams: boolean;
  deterministic_seed: number;
}

export interface HandwrittenRenderFallbackReport {
  fallback_glyph_events?: number;
  fallback_characters?: string[];
  fallback_fonts_used?: string[];
  math_expressions_rendered?: number;
  diagrams_rendered?: number;
}

export interface HandwrittenRender {
  id: string;
  user_id: string;
  document_id: string;
  profile_id: string | null;
  font_id: string;
  status: string;
  page_count: number;
  render_config: HandwritingRenderConfig;
  fallback_report: HandwrittenRenderFallbackReport;
  created_at: string;
  updated_at: string;
}

export interface HandwrittenRenderStartResponse {
  render: HandwrittenRender;
  job: HandwritingJob;
}

export interface GenerateFontStartResponse {
  profile: HandwritingProfile;
  job: HandwritingJob;
}

export type ExportFormat = 'pdf' | 'handwritten_pdf' | 'html' | 'markdown' | 'txt' | 'png' | 'svg';

export type ExportPdfTheme =
  'academic' | 'minimal' | 'modern' | 'exam_notes' | 'textbook' | 'research_notes';

export type ExportPageSize = 'A4' | 'A5' | 'Letter' | 'Legal' | 'custom';
export type ExportOrientation = 'portrait' | 'landscape';

export interface ExportMarginsMm {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export interface ExportConfiguration {
  document_id: string;
  format: ExportFormat;
  theme: ExportPdfTheme;
  page_size: ExportPageSize;
  orientation: ExportOrientation;
  custom_width_mm: number;
  custom_height_mm: number;
  margins: ExportMarginsMm;
  language: string;
  handwriting_profile_id: string | null;
  ready_made_font_id: string;
  font_size: number;
  handwriting_font_size: number;
  line_spacing: number;
  pen_color: HandwritingPenColor;
  custom_pen_hex: string;
  notebook_style: HandwritingPageStyle;
  natural_variation_enabled: boolean;
  dpi: number;
  include_cover: boolean;
  include_toc: boolean;
  include_page_numbers: boolean;
  include_headers: boolean;
  include_footers: boolean;
  include_source_references: boolean;
  include_formula_sheet: boolean;
  include_glossary: boolean;
  section_numbering: boolean;
  watermark_text: string | null;
  background_template: 'clean' | 'cream' | 'ruled' | 'grid';
  selected_sections: string[];
  playlist_separate_lectures: boolean;
}

export interface DocumentExport {
  id: string;
  user_id: string;
  document_id: string;
  format: ExportFormat | string;
  configuration: Record<string, unknown>;
  status: string;
  progress: number;
  execution_mode: string;
  file_name: string | null;
  mime_type: string | null;
  file_size: number;
  checksum: string | null;
  page_count: number;
  validation_report: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  expires_at: string | null;
}

export interface ExportPreviewResponse {
  format: ExportFormat | string;
  mime_type: string;
  content_text: string | null;
  preview_base64: string | null;
  page_count: number;
  warnings: string[];
}

// ---- Phase 8.5: Local Backup & Recovery ----

export interface BackupRecordItem {
  backup_id: string;
  filename: string;
  file_path: string;
  directory: string;
  created_at: string;
  size_bytes: number;
  sha256: string;
  app_version: string;
  alembic_revision: string | null;
  integrity_status: 'verified' | 'invalid' | 'unverified';
  db_integrity_ok: boolean;
  foreign_key_violations: number;
  file_count: number;
  table_counts: Record<string, number>;
  is_safety_backup: boolean;
  is_managed_deletable: boolean;
  error_message: string | null;
}

export interface BackupStatusResponse {
  default_backup_dir: string;
  suggested_destinations: string[];
  database_path: string;
  database_size_bytes: number;
  storage_file_count: number;
  storage_size_bytes: number;
  total_backups: number;
  last_backup: BackupRecordItem | null;
  included_scope: string[];
  excluded_scope: string[];
  keychain_note: string;
  manual_backup_note: string;
}

export interface BackupHistoryResponse {
  items: BackupRecordItem[];
  total: number;
}

export interface BackupCreateResponse {
  backup: BackupRecordItem;
  message: string;
}

export interface BackupVerifyResponse {
  valid: boolean;
  backup_id: string | null;
  filename: string;
  file_path: string;
  archive_sha256: string | null;
  created_at: string | null;
  app_version: string | null;
  alembic_revision: string | null;
  schema_compatible: boolean;
  db_integrity_ok: boolean;
  foreign_key_violations: number;
  checksums_verified: number;
  total_manifest_files: number;
  table_counts: Record<string, number>;
  contents_summary: string[];
  excluded_secrets_confirmed: boolean;
  errors: string[];
}

export interface BackupRestoreResponse {
  restored: boolean;
  restored_from: string;
  safety_backup_filename: string;
  safety_backup_path: string;
  db_integrity_ok: boolean;
  foreign_key_violations: number;
  restored_file_count: number;
  table_counts: Record<string, number>;
  message: string;
}

export interface BackupDeleteResponse {
  deleted: boolean;
  backup_id: string;
  filename: string;
  message: string;
}

export interface BackupRevealResponse {
  backup_id: string;
  directory: string;
  file_path: string;
  opened_in_finder: boolean;
  message: string;
}

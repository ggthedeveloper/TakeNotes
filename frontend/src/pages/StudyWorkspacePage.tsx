import { useEffect, useMemo, useState } from 'react';
import { AppShell } from '@/components/layout/AppShell';
import {
  AlertTriangle,
  Bookmark,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Edit3,
  FileText,
  GraduationCap,
  Layers,
  Play,
  RotateCcw,
  ShieldCheck,
  Shuffle,
  Sparkles,
  Trash2,
  XCircle,
} from 'lucide-react';
import { projectService } from '@/services/projectService';
import {
  DetailLevel,
  DifficultyLevel,
  FlashcardType,
  QuizQuestionType,
  StudyCitation,
  StudyExportFormat,
  StudyFlashcard,
  StudyMaterialDetail,
  StudyMaterialSummary,
  StudyQuizQuestion,
  StudySession,
  studyService,
  SummaryStyle,
} from '@/services/studyService';
import type { Project } from '@/types/api';

type StudioTab = 'summary' | 'flashcards' | 'quiz';

const SUMMARY_STYLES: Array<{ value: SummaryStyle; label: string }> = [
  { value: 'quick_revision', label: 'Quick Revision Sheet' },
  { value: 'detailed', label: 'Detailed Study Summary' },
  { value: 'exam_oriented', label: 'Exam-Oriented Summary' },
  { value: 'topic_wise', label: 'Topic-Wise Breakdown' },
  { value: 'definitions', label: 'Definitions & Glossaries' },
  { value: 'formulas', label: 'Formulas & Equations' },
  { value: 'key_concepts', label: 'Key Concepts' },
  { value: 'comparison', label: 'Concept Comparison' },
  { value: 'chapter_wise', label: 'Chapter / Lecture-Wise' },
];

const FLASHCARD_TYPES: Array<{ value: FlashcardType; label: string }> = [
  { value: 'qa', label: 'Question & Answer' },
  { value: 'definition', label: 'Term & Definition' },
  { value: 'concept', label: 'Concept & Explanation' },
  { value: 'formula', label: 'Formula / Theorem' },
  { value: 'comparison', label: 'Comparison Card' },
  { value: 'true_false', label: 'True / False' },
  { value: 'fill_blank', label: 'Fill in the Blank' },
];

const QUIZ_TYPES: Array<{ value: QuizQuestionType; label: string }> = [
  { value: 'mcq', label: 'Multiple Choice' },
  { value: 'multi_select', label: 'Multi-Select' },
  { value: 'true_false', label: 'True / False' },
  { value: 'fill_blank', label: 'Fill in the Blank' },
  { value: 'short_answer', label: 'Short Answer' },
];

function CitationChips({
  citations,
  onSelect,
}: {
  citations: StudyCitation[];
  onSelect?: (citation: StudyCitation) => void;
}) {
  if (!citations.length) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {citations.map((cit, idx) => (
        <button
          key={`${cit.citation_id}-${idx}`}
          type="button"
          onClick={() => onSelect?.(cit)}
          className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300 dark:hover:bg-indigo-900/60"
        >
          <BookOpen className="h-3 w-3" />
          <span>
            {cit.lecture_title || 'Lecture'}
            {cit.timestamp_label ? ` @ ${cit.timestamp_label}` : ''}
          </span>
        </button>
      ))}
    </div>
  );
}

export function StudyWorkspacePage() {
  const [activeTab, setActiveTab] = useState<StudioTab>('summary');
  const [projects, setProjects] = useState<Project[]>([]);
  const [materials, setMaterials] = useState<StudyMaterialSummary[]>([]);
  const [sessions, setSessions] = useState<StudySession[]>([]);
  const [selectedMaterial, setSelectedMaterial] = useState<StudyMaterialDetail | null>(null);
  const [selectedCitation, setSelectedCitation] = useState<StudyCitation | null>(null);
  const [materialFilter, setMaterialFilter] = useState<string>('all');

  // Shared generator inputs
  const [selectedCourseId, setSelectedCourseId] = useState<string>('');
  const [language, setLanguage] = useState<string>('en');
  const [topic, setTopic] = useState<string>('');
  const [titleInput, setTitleInput] = useState<string>('');
  const [allowExternal, setAllowExternal] = useState<boolean>(false);

  // Summary options
  const [summaryStyle, setSummaryStyle] = useState<SummaryStyle>('quick_revision');
  const [detailLevel, setDetailLevel] = useState<DetailLevel>('standard');

  // Flashcard options
  const [cardType, setCardType] = useState<FlashcardType>('qa');
  const [cardCount, setCardCount] = useState<number>(6);
  const [cardDifficulty, setCardDifficulty] = useState<DifficultyLevel>('mixed');

  // Quiz options
  const [quizTypes, setQuizTypes] = useState<QuizQuestionType[]>([
    'mcq',
    'true_false',
    'fill_blank',
    'short_answer',
  ]);
  const [quizCount, setQuizCount] = useState<number>(5);
  const [quizDifficulty, setQuizDifficulty] = useState<DifficultyLevel>('mixed');

  // Flashcard interactive state
  const [flashcardIndex, setFlashcardIndex] = useState<number>(0);
  const [cardFlipped, setCardFlipped] = useState<boolean>(false);
  const [cardOrder, setCardOrder] = useState<string[]>([]);
  const [editingCardId, setEditingCardId] = useState<string | null>(null);
  const [editPrompt, setEditPrompt] = useState<string>('');
  const [editAnswer, setEditAnswer] = useState<string>('');

  // Quiz interactive state
  const [activeSession, setActiveSession] = useState<StudySession | null>(null);
  const [draftAnswers, setDraftAnswers] = useState<Record<string, unknown>>({});

  // UI feedback
  const [loading, setLoading] = useState<boolean>(false);
  const [generating, setGenerating] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [renameTitle, setRenameTitle] = useState<string>('');

  async function refreshLibrary() {
    setLoading(true);
    try {
      const [projRes, matRes, sessRes] = await Promise.all([
        projectService.list(50, 0).catch(() => ({ items: [] as Project[] })),
        studyService.listMaterials(materialFilter),
        studyService.listSessions(),
      ]);
      setProjects(projRes.items || []);
      setMaterials(matRes.items || []);
      setSessions(sessRes.items || []);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load study materials.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refreshLibrary();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [materialFilter]);

  async function openMaterial(materialId: string) {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const detail = await studyService.getMaterial(materialId);
      setSelectedMaterial(detail);
      setRenameTitle(detail.title);
      setSelectedCitation(detail.citations[0] ?? null);
      if (detail.material_type === 'summary') {
        setActiveTab('summary');
      } else if (detail.material_type === 'flashcards') {
        setActiveTab('flashcards');
        setFlashcardIndex(0);
        setCardFlipped(false);
        setCardOrder(detail.flashcards.map((c) => c.id));
      } else if (detail.material_type === 'quiz') {
        setActiveTab('quiz');
        const existing = sessions.find(
          (s) => s.material_id === detail.id && s.status === 'in_progress',
        );
        if (existing) {
          const fullSess = await studyService.getSession(existing.id);
          setActiveSession(fullSess);
        } else {
          setActiveSession(null);
        }
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to open study material.');
    }
  }

  async function handleGenerate() {
    setGenerating(true);
    setErrorMsg(null);
    setStatusMsg(null);
    const courseIds = selectedCourseId ? [selectedCourseId] : [];
    const cleanTopic = topic.trim() || undefined;
    const cleanTitle = titleInput.trim() || undefined;
    try {
      let created: StudyMaterialDetail;
      if (activeTab === 'summary') {
        created = await studyService.generateSummary({
          title: cleanTitle,
          style: summaryStyle,
          detail_level: detailLevel,
          language,
          topic: cleanTopic,
          course_ids: courseIds,
          allow_external_transmission: allowExternal,
        });
      } else if (activeTab === 'flashcards') {
        created = await studyService.generateFlashcards({
          title: cleanTitle,
          card_type: cardType,
          count: cardCount,
          difficulty: cardDifficulty,
          language,
          topic: cleanTopic,
          course_ids: courseIds,
          allow_external_transmission: allowExternal,
        });
        setFlashcardIndex(0);
        setCardFlipped(false);
        setCardOrder(created.flashcards.map((c) => c.id));
      } else {
        created = await studyService.generateQuiz({
          title: cleanTitle,
          question_types: quizTypes.length ? quizTypes : ['mcq'],
          count: quizCount,
          difficulty: quizDifficulty,
          language,
          topic: cleanTopic,
          course_ids: courseIds,
          allow_external_transmission: allowExternal,
        });
        setActiveSession(null);
        setDraftAnswers({});
      }
      setSelectedMaterial(created);
      setRenameTitle(created.title);
      setSelectedCitation(created.citations[0] ?? null);
      setStatusMsg(`Generated "${created.title}" from your indexed lectures.`);
      await refreshLibrary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Generation failed.');
    } finally {
      setGenerating(false);
    }
  }

  async function handleRename() {
    if (!selectedMaterial || !renameTitle.trim()) return;
    try {
      const updated = await studyService.renameMaterial(selectedMaterial.id, renameTitle.trim());
      setSelectedMaterial(updated);
      setStatusMsg('Study material renamed.');
      await refreshLibrary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Rename failed.');
    }
  }

  async function handleDeleteMaterial(materialId: string) {
    try {
      await studyService.deleteMaterial(materialId);
      if (selectedMaterial?.id === materialId) {
        setSelectedMaterial(null);
        setActiveSession(null);
      }
      setStatusMsg('Study material deleted.');
      await refreshLibrary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Delete failed.');
    }
  }

  async function handleExport(format: StudyExportFormat) {
    if (!selectedMaterial) return;
    try {
      await studyService.exportMaterial(selectedMaterial.id, format);
      setStatusMsg(`Exported ${format.toUpperCase()} file.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : `Failed to export ${format}.`);
    }
  }

  const orderedFlashcards: StudyFlashcard[] = useMemo(() => {
    if (!selectedMaterial?.flashcards.length) return [];
    if (!cardOrder.length) return selectedMaterial.flashcards;
    const byId = new Map(selectedMaterial.flashcards.map((c) => [c.id, c]));
    const ordered = cardOrder
      .map((id) => byId.get(id))
      .filter((c): c is StudyFlashcard => Boolean(c));
    const missing = selectedMaterial.flashcards.filter((c) => !cardOrder.includes(c.id));
    return [...ordered, ...missing];
  }, [selectedMaterial, cardOrder]);

  const currentCard = orderedFlashcards[flashcardIndex] ?? null;

  function shuffleFlashcards() {
    if (!orderedFlashcards.length) return;
    const ids = orderedFlashcards.map((c) => c.id);
    for (let i = ids.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [ids[i], ids[j]] = [ids[j], ids[i]];
    }
    setCardOrder(ids);
    setFlashcardIndex(0);
    setCardFlipped(false);
  }

  async function updateCurrentCard(patch: {
    mastery_status?: 'new' | 'known' | 'difficult';
    is_bookmarked?: boolean;
    prompt?: string;
    answer?: string;
  }) {
    if (!currentCard || !selectedMaterial) return;
    try {
      const updated = await studyService.updateFlashcard(currentCard.id, patch);
      setSelectedMaterial({
        ...selectedMaterial,
        flashcards: selectedMaterial.flashcards.map((c) => (c.id === updated.id ? updated : c)),
      });
      setEditingCardId(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to update flashcard.');
    }
  }

  async function removeCard(cardId: string) {
    if (!selectedMaterial) return;
    try {
      await studyService.deleteFlashcard(cardId);
      const remaining = selectedMaterial.flashcards.filter((c) => c.id !== cardId);
      setSelectedMaterial({
        ...selectedMaterial,
        flashcards: remaining,
        flashcard_count: remaining.length,
      });
      setFlashcardIndex((prev) => Math.max(0, Math.min(prev, remaining.length - 1)));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to delete flashcard.');
    }
  }

  async function handleStartQuizSession() {
    if (!selectedMaterial) return;
    try {
      const session = await studyService.startSession(selectedMaterial.id, 'quiz');
      setActiveSession(session);
      setDraftAnswers({});
      setStatusMsg('Practice session started.');
      await refreshLibrary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to start quiz session.');
    }
  }

  async function handleSubmitQuestion(question: StudyQuizQuestion, skip = false) {
    if (!activeSession) return;
    try {
      const answer = skip ? null : (draftAnswers[question.id] ?? '');
      const res = await studyService.submitSessionResponse(activeSession.id, {
        question_id: question.id,
        submitted_answer: answer,
        skip,
        allow_external_transmission: allowExternal,
      });
      setActiveSession(res.session);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to submit response.');
    }
  }

  async function handleFinishSession() {
    if (!activeSession) return;
    try {
      const finished = await studyService.finishSession(activeSession.id);
      setActiveSession(finished);
      setStatusMsg(`Session completed with ${finished.score_percent.toFixed(1)}% score.`);
      await refreshLibrary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to finish session.');
    }
  }

  const responsesByQuestion = useMemo(() => {
    const map = new Map<string, StudySession['responses'][number]>();
    for (const r of activeSession?.responses ?? []) {
      if (r.question_id) map.set(r.question_id, r);
    }
    return map;
  }, [activeSession]);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col gap-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:flex-row lg:items-center lg:justify-between dark:border-slate-800/90 dark:bg-slate-900/90 dark:shadow-none">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
              <GraduationCap className="h-3.5 w-3.5" />
              <span>Study Workspace</span>
            </div>
            <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
              Summaries, Flashcards &amp; Practice Quizzes
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              Generate source-grounded study materials, review flashcards, and test yourself with
              cited lecture evidence.
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap gap-2">
            {(
              [
                { id: 'summary', label: 'Summary Studio', icon: FileText },
                { id: 'flashcards', label: 'Flashcard Studio', icon: Layers },
                { id: 'quiz', label: 'Quiz Studio', icon: Sparkles },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center gap-2 whitespace-nowrap rounded-xl px-3.5 py-2 text-sm font-medium transition ${
                    active
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200 dark:hover:bg-slate-800'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {statusMsg && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{statusMsg}</span>
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[370px_minmax(0,1fr)]">
          {/* Left column: Saved library + generator */}
          <div className="space-y-6">
            <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                Generate Study Material
              </h2>
              <div className="mt-4 space-y-3">
                <div>
                  <label
                    className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                    htmlFor="study-course"
                  >
                    Course Scope
                  </label>
                  <select
                    id="study-course"
                    value={selectedCourseId}
                    onChange={(e) => setSelectedCourseId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                  >
                    <option value="">All Indexed Courses</option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.title}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                      htmlFor="study-lang"
                    >
                      Language
                    </label>
                    <select
                      id="study-lang"
                      value={language}
                      onChange={(e) => setLanguage(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                    >
                      <option value="en">English</option>
                      <option value="hi">Hindi</option>
                      <option value="hinglish">Hinglish</option>
                    </select>
                  </div>
                  <div>
                    <label
                      className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                      htmlFor="study-topic"
                    >
                      Topic / Focus
                    </label>
                    <input
                      id="study-topic"
                      type="text"
                      value={topic}
                      onChange={(e) => setTopic(e.target.value)}
                      placeholder="e.g. Eigenvalues"
                      className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                    />
                  </div>
                </div>

                <div>
                  <label
                    className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                    htmlFor="study-title"
                  >
                    Custom Title (optional)
                  </label>
                  <input
                    id="study-title"
                    type="text"
                    value={titleInput}
                    onChange={(e) => setTitleInput(e.target.value)}
                    placeholder="Auto-generated if blank"
                    className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                  />
                </div>

                {activeTab === 'summary' && (
                  <div className="grid grid-cols-1 gap-3">
                    <div>
                      <label
                        className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                        htmlFor="summary-style"
                      >
                        Summary Style
                      </label>
                      <select
                        id="summary-style"
                        value={summaryStyle}
                        onChange={(e) => setSummaryStyle(e.target.value as SummaryStyle)}
                        className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                      >
                        {SUMMARY_STYLES.map((s) => (
                          <option key={s.value} value={s.value}>
                            {s.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label
                        className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                        htmlFor="detail-level"
                      >
                        Detail Level
                      </label>
                      <select
                        id="detail-level"
                        value={detailLevel}
                        onChange={(e) => setDetailLevel(e.target.value as DetailLevel)}
                        className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                      >
                        <option value="concise">Concise</option>
                        <option value="standard">Standard</option>
                        <option value="deep">Deep</option>
                      </select>
                    </div>
                  </div>
                )}

                {activeTab === 'flashcards' && (
                  <div className="grid grid-cols-3 gap-2">
                    <div className="col-span-3 sm:col-span-1">
                      <label
                        className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                        htmlFor="card-type"
                      >
                        Card Type
                      </label>
                      <select
                        id="card-type"
                        value={cardType}
                        onChange={(e) => setCardType(e.target.value as FlashcardType)}
                        className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-2 text-sm"
                      >
                        {FLASHCARD_TYPES.map((t) => (
                          <option key={t.value} value={t.value}>
                            {t.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label
                        className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                        htmlFor="card-count"
                      >
                        Count
                      </label>
                      <input
                        id="card-count"
                        type="number"
                        min={1}
                        max={20}
                        value={cardCount}
                        onChange={(e) => setCardCount(Number(e.target.value) || 6)}
                        className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-2 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label
                        className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                        htmlFor="card-diff"
                      >
                        Difficulty
                      </label>
                      <select
                        id="card-diff"
                        value={cardDifficulty}
                        onChange={(e) => setCardDifficulty(e.target.value as DifficultyLevel)}
                        className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-2 text-sm"
                      >
                        <option value="mixed">Mixed</option>
                        <option value="easy">Easy</option>
                        <option value="medium">Medium</option>
                        <option value="hard">Hard</option>
                      </select>
                    </div>
                  </div>
                )}

                {activeTab === 'quiz' && (
                  <div className="space-y-2">
                    <div>
                      <span className="block text-xs font-medium text-slate-700 dark:text-slate-200">
                        Question Types
                      </span>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        {QUIZ_TYPES.map((qt) => {
                          const checked = quizTypes.includes(qt.value);
                          return (
                            <button
                              key={qt.value}
                              type="button"
                              onClick={() =>
                                setQuizTypes((prev) =>
                                  checked
                                    ? prev.length > 1
                                      ? prev.filter((x) => x !== qt.value)
                                      : prev
                                    : [...prev, qt.value],
                                )
                              }
                              className={`rounded-lg border px-2.5 py-1 text-xs font-medium ${
                                checked
                                  ? 'border-indigo-600 bg-indigo-50 text-indigo-700 dark:border-indigo-500 dark:bg-indigo-950/60 dark:text-indigo-300'
                                  : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300'
                              }`}
                            >
                              {qt.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label
                          className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                          htmlFor="quiz-count"
                        >
                          Question Count
                        </label>
                        <input
                          id="quiz-count"
                          type="number"
                          min={1}
                          max={20}
                          value={quizCount}
                          onChange={(e) => setQuizCount(Number(e.target.value) || 5)}
                          className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label
                          className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                          htmlFor="quiz-diff"
                        >
                          Difficulty
                        </label>
                        <select
                          id="quiz-diff"
                          value={quizDifficulty}
                          onChange={(e) => setQuizDifficulty(e.target.value as DifficultyLevel)}
                          className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
                        >
                          <option value="mixed">Mixed</option>
                          <option value="easy">Easy</option>
                          <option value="medium">Medium</option>
                          <option value="hard">Hard</option>
                        </select>
                      </div>
                    </div>
                  </div>
                )}

                <label className="flex items-start gap-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-2.5 text-xs text-slate-600 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={allowExternal}
                    onChange={(e) => setAllowExternal(e.target.checked)}
                    className="mt-0.5 rounded border-slate-300 dark:border-slate-700"
                  />
                  <span>
                    Allow optional external AI provider transmission (off by default — stays local)
                  </span>
                </label>

                <button
                  type="button"
                  disabled={generating}
                  onClick={handleGenerate}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-60"
                >
                  <Sparkles className="h-4 w-4" />
                  {generating
                    ? 'Generating...'
                    : activeTab === 'summary'
                      ? 'Generate Summary'
                      : activeTab === 'flashcards'
                        ? 'Generate Flashcard Deck'
                        : 'Generate Practice Quiz'}
                </button>
              </div>
            </section>

            {/* Saved Materials Library */}
            <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Saved Study Materials
                </h2>
                <select
                  aria-label="Filter materials"
                  value={materialFilter}
                  onChange={(e) => setMaterialFilter(e.target.value)}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 px-2 py-1 text-xs"
                >
                  <option value="all">All</option>
                  <option value="summary">Summaries</option>
                  <option value="flashcards">Flashcards</option>
                  <option value="quiz">Quizzes</option>
                </select>
              </div>

              {loading ? (
                <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
                  Loading saved materials...
                </p>
              ) : materials.length === 0 ? (
                <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
                  No saved study materials yet. Generate one above from your indexed lectures.
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {materials.map((item) => {
                    const selected = selectedMaterial?.id === item.id;
                    return (
                      <li
                        key={item.id}
                        className={`flex items-center justify-between gap-2 rounded-xl border p-3 transition ${
                          selected
                            ? 'border-indigo-300 bg-indigo-50/70 dark:border-indigo-700 dark:bg-indigo-950/60'
                            : 'border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/70'
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => openMaterial(item.id)}
                          className="min-w-0 flex-1 text-left"
                        >
                          <div className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                            {item.title}
                          </div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                            <span className="uppercase">{item.material_type}</span>
                            <span>• {item.language}</span>
                            {item.flashcard_count > 0 && (
                              <span>• {item.flashcard_count} cards</span>
                            )}
                            {item.question_count > 0 && <span>• {item.question_count} Qs</span>}
                          </div>
                        </button>
                        <button
                          type="button"
                          aria-label={`Delete ${item.title}`}
                          onClick={() => handleDeleteMaterial(item.id)}
                          className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}

              {sessions.length > 0 && (
                <div className="mt-5 border-t border-slate-100 dark:border-slate-800 pt-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    Recent Practice Sessions
                  </h3>
                  <ul className="mt-2 space-y-1.5">
                    {sessions.slice(0, 5).map((sess) => (
                      <li
                        key={sess.id}
                        className="flex items-center justify-between rounded-lg bg-slate-50 dark:bg-slate-800/70 px-3 py-2 text-xs text-slate-700 dark:text-slate-200"
                      >
                        <span>
                          {sess.session_type.toUpperCase()} • {sess.status.replace(/_/g, ' ')}
                        </span>
                        <span className="font-semibold text-indigo-700 dark:text-indigo-300">
                          {sess.score_percent.toFixed(0)}% ({sess.correct_count}/
                          {sess.attempted_count})
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          </div>

          {/* Right column: Active Studio View + Citations + Export */}
          <div className="min-w-0 space-y-6">
            {!selectedMaterial ? (
              <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 p-10 text-center">
                <GraduationCap className="mx-auto h-10 w-10 text-indigo-500" />
                <h2 className="mt-3 text-lg font-semibold text-slate-900 dark:text-slate-100">
                  Ready to Build Your Study Deck
                </h2>
                <p className="mx-auto mt-1 max-w-md text-sm text-slate-600 dark:text-slate-300">
                  Choose Summary Studio, Flashcard Studio, or Quiz Studio on the left to generate
                  citation-backed study materials from your indexed courses.
                </p>
              </div>
            ) : (
              <div className="space-y-5">
                {/* Material Header & Export Bar */}
                <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex flex-1 items-center gap-2">
                      <input
                        aria-label="Study material title"
                        type="text"
                        value={renameTitle}
                        onChange={(e) => setRenameTitle(e.target.value)}
                        className="w-full max-w-md rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5 text-base font-semibold text-slate-900 dark:text-slate-100"
                      />
                      <button
                        type="button"
                        onClick={handleRename}
                        className="rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/70"
                      >
                        Rename
                      </button>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                      <ShieldCheck className="h-4 w-4 text-emerald-600" />
                      <span>
                        {selectedMaterial.provider} ({selectedMaterial.model})
                      </span>
                    </div>
                  </div>

                  {selectedMaterial.insufficient_evidence && (
                    <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                      <strong>Insufficient Evidence:</strong>{' '}
                      {selectedMaterial.missing_information ||
                        'No indexed lecture chunks matched this scope.'}
                    </div>
                  )}

                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 dark:border-slate-800 pt-3">
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 dark:text-slate-300">
                      <Download className="h-3.5 w-3.5" />
                      Export:
                    </span>
                    {(['pdf', 'html', 'markdown', 'txt', 'csv', 'json'] as StudyExportFormat[]).map(
                      (fmt) => (
                        <button
                          key={fmt}
                          type="button"
                          onClick={() => handleExport(fmt)}
                          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 px-2.5 py-1 text-xs font-medium uppercase text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:bg-slate-800"
                        >
                          {fmt}
                        </button>
                      ),
                    )}
                  </div>
                </div>

                {/* SUMMARY VIEW */}
                {selectedMaterial.material_type === 'summary' && (
                  <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
                    {selectedMaterial.content.overview && (
                      <div className="rounded-xl bg-slate-50 dark:bg-slate-800/70 p-4 text-sm leading-relaxed text-slate-800 dark:text-slate-200">
                        {selectedMaterial.content.overview}
                      </div>
                    )}

                    {(selectedMaterial.content.sections || []).map((sec, idx) => (
                      <div
                        key={`${sec.heading}-${idx}`}
                        className="border-t border-slate-100 dark:border-slate-800 pt-4"
                      >
                        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                          {sec.heading}
                        </h3>
                        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-700 dark:text-slate-200">
                          {sec.points.map((pt, pIdx) => (
                            <li key={pIdx}>{pt}</li>
                          ))}
                        </ul>
                      </div>
                    ))}

                    {(selectedMaterial.content.definitions || []).length > 0 && (
                      <div className="border-t border-slate-100 dark:border-slate-800 pt-4">
                        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                          Definitions
                        </h3>
                        <dl className="mt-2 space-y-2">
                          {(selectedMaterial.content.definitions || []).map((item, idx) => (
                            <div
                              key={idx}
                              className="rounded-lg bg-slate-50 dark:bg-slate-800/70 p-3 text-sm"
                            >
                              <dt className="font-semibold text-slate-900 dark:text-slate-100">
                                {item.term}
                              </dt>
                              <dd className="mt-0.5 text-slate-700 dark:text-slate-200">
                                {item.definition}
                              </dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    )}

                    {(selectedMaterial.content.key_takeaways || []).length > 0 && (
                      <div className="border-t border-slate-100 dark:border-slate-800 pt-4">
                        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                          Key Takeaways
                        </h3>
                        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-200">
                          {(selectedMaterial.content.key_takeaways || []).map((item, idx) => (
                            <li key={idx}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <CitationChips
                      citations={selectedMaterial.citations}
                      onSelect={setSelectedCitation}
                    />
                  </div>
                )}

                {/* FLASHCARDS VIEW */}
                {selectedMaterial.material_type === 'flashcards' && (
                  <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
                    {orderedFlashcards.length === 0 ? (
                      <p className="text-sm text-slate-600 dark:text-slate-300">
                        No flashcards in this deck.
                      </p>
                    ) : (
                      currentCard && (
                        <div className="space-y-4">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
                              Card {flashcardIndex + 1} of {orderedFlashcards.length} •{' '}
                              <span className="uppercase">{currentCard.mastery_status}</span>
                            </span>
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                onClick={shuffleFlashcards}
                                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-800 px-2.5 py-1 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/70"
                              >
                                <Shuffle className="h-3.5 w-3.5" />
                                Shuffle
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  updateCurrentCard({ is_bookmarked: !currentCard.is_bookmarked })
                                }
                                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-medium ${
                                  currentCard.is_bookmarked
                                    ? 'border-amber-300 bg-amber-50 text-amber-800'
                                    : 'border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/70'
                                }`}
                              >
                                <Bookmark className="h-3.5 w-3.5" />
                                {currentCard.is_bookmarked ? 'Bookmarked' : 'Bookmark'}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingCardId(currentCard.id);
                                  setEditPrompt(currentCard.prompt);
                                  setEditAnswer(currentCard.answer);
                                }}
                                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-800 px-2.5 py-1 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/70"
                              >
                                <Edit3 className="h-3.5 w-3.5" />
                                Edit
                              </button>
                              <button
                                type="button"
                                onClick={() => removeCard(currentCard.id)}
                                className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                                Delete
                              </button>
                            </div>
                          </div>

                          {editingCardId === currentCard.id ? (
                            <div className="space-y-3 rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 dark:border-indigo-800 dark:bg-indigo-950/40">
                              <textarea
                                aria-label="Edit flashcard prompt"
                                rows={2}
                                value={editPrompt}
                                onChange={(e) => setEditPrompt(e.target.value)}
                                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 p-2 text-sm"
                              />
                              <textarea
                                aria-label="Edit flashcard answer"
                                rows={3}
                                value={editAnswer}
                                onChange={(e) => setEditAnswer(e.target.value)}
                                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 p-2 text-sm"
                              />
                              <div className="flex gap-2">
                                <button
                                  type="button"
                                  onClick={() =>
                                    updateCurrentCard({ prompt: editPrompt, answer: editAnswer })
                                  }
                                  className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white"
                                >
                                  Save Card
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setEditingCardId(null)}
                                  className="rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200"
                                >
                                  Cancel
                                </button>
                              </div>
                            </div>
                          ) : (
                            <div
                              onClick={() => setCardFlipped((f) => !f)}
                              role="button"
                              tabIndex={0}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' || e.key === ' ') {
                                  e.preventDefault();
                                  setCardFlipped((f) => !f);
                                }
                              }}
                              className="min-h-[180px] cursor-pointer rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-6 transition hover:border-indigo-300"
                            >
                              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
                                {cardFlipped ? 'Answer' : 'Prompt'} • {currentCard.card_type}
                              </div>
                              <div className="mt-3 text-base font-medium text-slate-900 dark:text-slate-100">
                                {cardFlipped ? currentCard.answer : currentCard.prompt}
                              </div>
                              {cardFlipped && currentCard.explanation && (
                                <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">
                                  {currentCard.explanation}
                                </p>
                              )}
                              <p className="mt-4 text-xs text-slate-400">
                                Click or press Space to{' '}
                                {cardFlipped ? 'show prompt' : 'reveal answer'}
                              </p>
                            </div>
                          )}

                          <CitationChips
                            citations={currentCard.citations}
                            onSelect={setSelectedCitation}
                          />

                          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                disabled={flashcardIndex === 0}
                                onClick={() => {
                                  setFlashcardIndex((i) => Math.max(0, i - 1));
                                  setCardFlipped(false);
                                }}
                                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5 text-xs font-medium disabled:opacity-50"
                              >
                                <ChevronLeft className="h-4 w-4" />
                                Prev
                              </button>
                              <button
                                type="button"
                                disabled={flashcardIndex >= orderedFlashcards.length - 1}
                                onClick={() => {
                                  setFlashcardIndex((i) =>
                                    Math.min(orderedFlashcards.length - 1, i + 1),
                                  );
                                  setCardFlipped(false);
                                }}
                                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5 text-xs font-medium disabled:opacity-50"
                              >
                                Next
                                <ChevronRight className="h-4 w-4" />
                              </button>
                            </div>

                            <div className="flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                onClick={() => updateCurrentCard({ mastery_status: 'difficult' })}
                                className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800 hover:bg-amber-100"
                              >
                                Mark Difficult
                              </button>
                              <button
                                type="button"
                                onClick={() => updateCurrentCard({ mastery_status: 'known' })}
                                className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                              >
                                Mark Known
                              </button>
                            </div>
                          </div>
                        </div>
                      )
                    )}
                  </div>
                )}

                {/* QUIZ VIEW */}
                {selectedMaterial.material_type === 'quiz' && (
                  <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                          Practice Quiz ({selectedMaterial.quiz_questions.length} questions)
                        </h3>
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          Objective questions are graded deterministically; short-answer responses
                          are automatically evaluated against lecture evidence.
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        {!activeSession ? (
                          <button
                            type="button"
                            onClick={handleStartQuizSession}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                          >
                            <Play className="h-3.5 w-3.5" />
                            Start Quiz Session
                          </button>
                        ) : activeSession.status === 'in_progress' ? (
                          <button
                            type="button"
                            onClick={handleFinishSession}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Finish &amp; View Results
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={handleStartQuizSession}
                            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Retake Quiz
                          </button>
                        )}
                      </div>
                    </div>

                    {activeSession && (
                      <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-4 sm:grid-cols-4">
                        <div>
                          <div className="text-xs text-slate-500 dark:text-slate-400">Score</div>
                          <div className="text-lg font-bold text-indigo-700">
                            {activeSession.score_percent.toFixed(1)}%
                          </div>
                        </div>
                        <div>
                          <div className="text-xs text-slate-500 dark:text-slate-400">Correct</div>
                          <div className="text-lg font-bold text-emerald-700">
                            {activeSession.correct_count}
                          </div>
                        </div>
                        <div>
                          <div className="text-xs text-slate-500 dark:text-slate-400">
                            Incorrect
                          </div>
                          <div className="text-lg font-bold text-rose-700">
                            {activeSession.incorrect_count}
                          </div>
                        </div>
                        <div>
                          <div className="text-xs text-slate-500 dark:text-slate-400">Skipped</div>
                          <div className="text-lg font-bold text-slate-700 dark:text-slate-200">
                            {activeSession.skipped_count}
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="space-y-4">
                      {selectedMaterial.quiz_questions.map((q, idx) => {
                        const existingResp = responsesByQuestion.get(q.id);
                        const draft = draftAnswers[q.id];
                        return (
                          <div
                            key={q.id}
                            className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                                Q{idx + 1}. {q.question_text}
                              </div>
                              <span className="shrink-0 rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-xs font-medium uppercase text-slate-600 dark:text-slate-300">
                                {q.question_type}
                              </span>
                            </div>

                            {(q.question_type === 'mcq' || q.question_type === 'true_false') && (
                              <div className="space-y-1.5">
                                {q.options.map((opt) => {
                                  const optValue = typeof opt === 'string' ? opt : opt.id;
                                  const optLabel =
                                    typeof opt === 'string' ? opt : `${opt.id}. ${opt.text}`;
                                  return (
                                    <label
                                      key={optValue}
                                      className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-slate-800/70"
                                    >
                                      <input
                                        type="radio"
                                        name={`q-${q.id}`}
                                        checked={draft === optValue}
                                        disabled={
                                          !activeSession || activeSession.status === 'completed'
                                        }
                                        onChange={() =>
                                          setDraftAnswers((prev) => ({ ...prev, [q.id]: optValue }))
                                        }
                                      />
                                      <span>{optLabel}</span>
                                    </label>
                                  );
                                })}
                              </div>
                            )}

                            {q.question_type === 'multi_select' && (
                              <div className="space-y-1.5">
                                {q.options.map((opt) => {
                                  const optValue = typeof opt === 'string' ? opt : opt.id;
                                  const optLabel =
                                    typeof opt === 'string' ? opt : `${opt.id}. ${opt.text}`;
                                  const arr = Array.isArray(draft) ? (draft as string[]) : [];
                                  const checked = arr.includes(optValue);
                                  return (
                                    <label
                                      key={optValue}
                                      className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2 text-sm hover:bg-slate-50 dark:hover:bg-slate-800/70"
                                    >
                                      <input
                                        type="checkbox"
                                        checked={checked}
                                        disabled={
                                          !activeSession || activeSession.status === 'completed'
                                        }
                                        onChange={() =>
                                          setDraftAnswers((prev) => {
                                            const current = Array.isArray(prev[q.id])
                                              ? (prev[q.id] as string[])
                                              : [];
                                            return {
                                              ...prev,
                                              [q.id]: checked
                                                ? current.filter((x) => x !== optValue)
                                                : [...current, optValue],
                                            };
                                          })
                                        }
                                      />
                                      <span>{optLabel}</span>
                                    </label>
                                  );
                                })}
                              </div>
                            )}

                            {(q.question_type === 'fill_blank' ||
                              q.question_type === 'short_answer') && (
                              <textarea
                                aria-label={`Answer for question ${idx + 1}`}
                                rows={q.question_type === 'short_answer' ? 3 : 1}
                                value={typeof draft === 'string' ? draft : ''}
                                disabled={!activeSession || activeSession.status === 'completed'}
                                onChange={(e) =>
                                  setDraftAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))
                                }
                                placeholder="Type your answer..."
                                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                              />
                            )}

                            {activeSession && activeSession.status === 'in_progress' && (
                              <div className="flex flex-wrap items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => handleSubmitQuestion(q, false)}
                                  className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                                >
                                  Submit Answer
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleSubmitQuestion(q, true)}
                                  className="rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5 text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/70"
                                >
                                  Skip
                                </button>
                              </div>
                            )}

                            {existingResp && (
                              <div
                                className={`rounded-lg border p-3 text-xs ${
                                  existingResp.is_skipped
                                    ? 'border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 text-slate-700 dark:text-slate-200'
                                    : existingResp.is_correct
                                      ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                                      : 'border-rose-200 bg-rose-50 text-rose-900'
                                }`}
                              >
                                <div className="flex items-center gap-1.5 font-semibold">
                                  {existingResp.is_correct ? (
                                    <CheckCircle2 className="h-4 w-4" />
                                  ) : (
                                    <XCircle className="h-4 w-4" />
                                  )}
                                  <span>
                                    {existingResp.is_skipped
                                      ? 'Skipped'
                                      : existingResp.is_correct
                                        ? 'Correct'
                                        : 'Needs Review'}{' '}
                                    ({Math.round(existingResp.score * 100)}%) •{' '}
                                    {existingResp.grading_method}
                                  </span>
                                </div>
                                <p className="mt-1">{existingResp.feedback_text}</p>
                                {existingResp.missing_concepts.length > 0 && (
                                  <p className="mt-1">
                                    <strong>Missing concepts:</strong>{' '}
                                    {existingResp.missing_concepts.join(', ')}
                                  </p>
                                )}
                              </div>
                            )}

                            <CitationChips citations={q.citations} onSelect={setSelectedCitation} />
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Citation Inspector Panel */}
                {selectedCitation && (
                  <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-4 dark:border-indigo-800 dark:bg-indigo-950/50">
                    <div className="text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">
                      Citation Evidence
                    </div>
                    <div className="mt-1 text-sm font-medium text-slate-900 dark:text-slate-100">
                      {selectedCitation.course_name || 'Course'} —{' '}
                      {selectedCitation.lecture_title || 'Lecture'}{' '}
                      {selectedCitation.timestamp_label
                        ? `(${selectedCitation.timestamp_label})`
                        : ''}
                    </div>
                    {selectedCitation.excerpt && (
                      <p className="mt-1 text-sm text-slate-700 dark:text-slate-200">
                        {selectedCitation.excerpt}
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}

export default StudyWorkspacePage;

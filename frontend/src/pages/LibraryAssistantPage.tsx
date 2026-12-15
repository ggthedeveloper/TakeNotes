import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  Archive,
  ArchiveRestore,
  BookOpen,
  Check,
  CheckCircle2,
  Clock,
  Edit2,
  ExternalLink,
  MessageSquare,
  Plus,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { projectService } from '@/services/projectService';
import {
  ragService,
  type RAGCitation,
  type RAGConversationMessage,
  type RAGConversationSummary,
} from '@/services/ragService';
import { cn } from '@/utils/cn';

export function LibraryAssistantPage() {
  const queryClient = useQueryClient();
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [includeArchived, setIncludeArchived] = useState(false);
  const [question, setQuestion] = useState('');
  const [failedDraft, setFailedDraft] = useState<string | null>(null);
  const [selectedCourseId, setSelectedCourseId] = useState<string>('');
  const [allowExternal, setAllowExternal] = useState(false);
  const [activeCitation, setActiveCitation] = useState<RAGCitation | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const projectsQuery = useQuery({
    queryKey: ['projects', 'rag-filter'],
    queryFn: () => projectService.list(50, 0),
  });

  const conversationsQuery = useQuery({
    queryKey: ['rag-conversations', includeArchived, searchTerm],
    queryFn: () =>
      ragService.listConversations({
        limit: 50,
        include_archived: includeArchived,
        search: searchTerm.trim() || undefined,
      }),
  });

  const detailQuery = useQuery({
    queryKey: ['rag-conversation-detail', activeConvId],
    queryFn: () => ragService.getConversation(activeConvId!),
    enabled: Boolean(activeConvId),
  });

  const createConvMutation = useMutation({
    mutationFn: (payload: { title?: string; course_ids?: string[] }) =>
      ragService.createConversation(payload),
    onSuccess: (created) => {
      setActiveConvId(created.id);
      setActiveCitation(null);
      queryClient.invalidateQueries({ queryKey: ['rag-conversations'] });
    },
  });

  const updateConvMutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: { title?: string; status?: 'active' | 'archived'; course_ids?: string[] };
    }) => ragService.updateConversation(id, payload),
    onSuccess: () => {
      setRenamingId(null);
      queryClient.invalidateQueries({ queryKey: ['rag-conversations'] });
      if (activeConvId) {
        queryClient.invalidateQueries({ queryKey: ['rag-conversation-detail', activeConvId] });
      }
    },
  });

  const deleteConvMutation = useMutation({
    mutationFn: (id: string) => ragService.deleteConversation(id),
    onSuccess: (_data, deletedId) => {
      setConfirmDeleteId(null);
      if (activeConvId === deletedId) {
        setActiveConvId(null);
        setActiveCitation(null);
      }
      queryClient.invalidateQueries({ queryKey: ['rag-conversations'] });
    },
  });

  const sendMessageMutation = useMutation({
    mutationFn: async (textToSend: string) => {
      let targetId = activeConvId;
      if (!targetId) {
        const created = await ragService.createConversation({
          title: textToSend.slice(0, 80),
          course_ids: selectedCourseId ? [selectedCourseId] : [],
        });
        targetId = created.id;
        setActiveConvId(created.id);
      }
      return ragService.sendMessage(targetId, {
        query: textToSend,
        course_ids: selectedCourseId ? [selectedCourseId] : [],
        allow_external_transmission: allowExternal,
      });
    },
    onSuccess: (turn) => {
      setQuestion('');
      setFailedDraft(null);
      setActiveConvId(turn.conversation.id);
      setActiveCitation(turn.assistant_message.citations[0] ?? null);
      queryClient.setQueryData(
        ['rag-conversation-detail', turn.conversation.id],
        (
          prev:
            (typeof turn.conversation & { messages?: (typeof turn.user_message)[] }) | undefined,
        ) => {
          const existing = prev?.messages ?? [];
          const nextMessages = [...existing];
          if (!nextMessages.some((m) => m.id === turn.user_message.id)) {
            nextMessages.push(turn.user_message);
          }
          if (!nextMessages.some((m) => m.id === turn.assistant_message.id)) {
            nextMessages.push(turn.assistant_message);
          }
          return {
            ...turn.conversation,
            messages: nextMessages,
          };
        },
      );
      queryClient.invalidateQueries({ queryKey: ['rag-conversations'] });
      queryClient.invalidateQueries({
        queryKey: ['rag-conversation-detail', turn.conversation.id],
      });
    },
    onError: (_err, textToSend) => {
      setFailedDraft(textToSend);
    },
  });

  const submitCurrentQuestion = (overrideText?: string) => {
    const trimmed = (overrideText ?? question).trim();
    if (!trimmed || sendMessageMutation.isPending) return;
    sendMessageMutation.mutate(trimmed);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    submitCurrentQuestion();
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submitCurrentQuestion();
    }
  };

  const handleNewConversation = () => {
    setActiveConvId(null);
    setActiveCitation(null);
    setFailedDraft(null);
    createConvMutation.mutate({
      title: 'New Conversation',
      course_ids: selectedCourseId ? [selectedCourseId] : [],
    });
  };

  const conversations: RAGConversationSummary[] = conversationsQuery.data?.items ?? [];
  const messages: RAGConversationMessage[] = detailQuery.data?.messages ?? [];
  const activeConversation = detailQuery.data?.conversation;

  const errorMessage =
    sendMessageMutation.error instanceof Error
      ? sendMessageMutation.error.message
      : sendMessageMutation.error
        ? 'Could not complete your request. Please try again.'
        : null;

  return (
    <AppShell>
      <div className="space-y-4">
        <header className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
              <Sparkles className="h-6 w-6 text-indigo-600 dark:text-indigo-400" />
              Ask My Library
            </h1>
            <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
              Multi-turn academic assistant grounded in your indexed lectures and citations.
            </p>
          </div>
          <span className="inline-flex w-fit items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
            <BookOpen className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
            Local-first persistent study context
          </span>
        </header>

        <div className="grid grid-cols-1 gap-4 lg:h-[calc(100vh-11.5rem)] lg:min-h-[600px] lg:grid-cols-12">
          {/* Conversation Sidebar */}
          <aside className="order-2 flex flex-col space-y-3 rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:order-1 lg:col-span-3 lg:overflow-hidden dark:border-slate-800/90 dark:bg-slate-900/90 dark:shadow-none">
            <button
              type="button"
              onClick={handleNewConversation}
              disabled={createConvMutation.isPending}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white transition-colors hover:bg-indigo-700 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" />
              New Conversation
            </button>

            <input
              type="search"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search conversations..."
              aria-label="Search conversations"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />

            <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
              <input
                type="checkbox"
                checked={includeArchived}
                onChange={(e) => setIncludeArchived(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
              />
              Show archived
            </label>

            {conversationsQuery.isLoading ? (
              <p className="text-xs text-slate-500">Loading conversations...</p>
            ) : conversations.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500 dark:border-slate-800">
                No conversations yet. Ask a question to start studying.
              </div>
            ) : (
              <ul className="max-h-80 space-y-1.5 overflow-y-auto lg:max-h-[32rem]">
                {conversations.map((conv) => (
                  <li
                    key={conv.id}
                    className={cn(
                      'rounded-lg border p-2.5 text-xs transition-colors',
                      activeConvId === conv.id
                        ? 'border-indigo-500 bg-indigo-50/70 dark:bg-indigo-950/50'
                        : 'border-slate-200 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/40',
                    )}
                  >
                    {renamingId === conv.id ? (
                      <div className="flex items-center gap-1">
                        <input
                          type="text"
                          value={renameText}
                          onChange={(e) => setRenameText(e.target.value)}
                          aria-label="Rename conversation"
                          className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            updateConvMutation.mutate({
                              id: conv.id,
                              payload: { title: renameText },
                            })
                          }
                          aria-label="Save conversation name"
                          className="rounded bg-indigo-600 p-1 text-white"
                        >
                          <Check className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setActiveConvId(conv.id);
                            setActiveCitation(null);
                          }}
                          className="min-w-0 flex-1 text-left font-medium text-slate-800 dark:text-slate-200"
                        >
                          <span className="line-clamp-2 break-words">{conv.title}</span>
                          {conv.status === 'archived' && (
                            <span className="mt-1 inline-block rounded bg-slate-200 px-1.5 py-0.5 text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                              Archived
                            </span>
                          )}
                        </button>
                        <div className="flex shrink-0 items-center gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              setRenamingId(conv.id);
                              setRenameText(conv.title);
                            }}
                            aria-label={`Rename ${conv.title}`}
                            className="rounded p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              updateConvMutation.mutate({
                                id: conv.id,
                                payload: {
                                  status: conv.status === 'archived' ? 'active' : 'archived',
                                },
                              })
                            }
                            aria-label={
                              conv.status === 'archived'
                                ? `Unarchive ${conv.title}`
                                : `Archive ${conv.title}`
                            }
                            className="rounded p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                          >
                            {conv.status === 'archived' ? (
                              <ArchiveRestore className="h-3.5 w-3.5" />
                            ) : (
                              <Archive className="h-3.5 w-3.5" />
                            )}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(conv.id)}
                            aria-label={`Delete ${conv.title}`}
                            className="rounded p-1 text-slate-400 hover:text-rose-600"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    )}

                    {confirmDeleteId === conv.id && (
                      <div className="mt-2 flex items-center justify-between gap-2 border-t border-slate-200 pt-2 dark:border-slate-700">
                        <span className="text-[11px] text-rose-600">Delete permanently?</span>
                        <div className="flex gap-1">
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded border border-slate-300 px-2 py-0.5 text-[11px]"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() => deleteConvMutation.mutate(conv.id)}
                            className="rounded bg-rose-600 px-2 py-0.5 text-[11px] text-white"
                          >
                            Confirm
                          </button>
                        </div>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </aside>

          {/* Main Conversation Workspace */}
          <section className="order-1 flex min-h-[420px] flex-col lg:order-2 lg:col-span-6 lg:min-h-0">
            <div className="flex flex-1 flex-col justify-between space-y-4 rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] sm:p-5 lg:overflow-hidden dark:border-slate-800/90 dark:bg-slate-900/90 dark:shadow-none">
              {activeConversation?.summary_text && (
                <div className="rounded-lg border border-indigo-100 bg-indigo-50/50 p-3 text-xs text-slate-700 dark:border-indigo-900/50 dark:bg-indigo-950/30 dark:text-slate-300">
                  {activeConversation.summary_text}
                </div>
              )}

              {detailQuery.isLoading ? (
                <p className="py-8 text-center text-sm text-slate-500">Loading messages...</p>
              ) : messages.length === 0 ? (
                <div className="py-10 text-center">
                  <MessageSquare className="mx-auto h-8 w-8 text-slate-300 dark:text-slate-700" />
                  <p className="mt-2 text-sm font-medium text-slate-700 dark:text-slate-300">
                    Start an academic conversation
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Ask a question in English, Hindi, or Hinglish, then follow up naturally.
                  </p>
                </div>
              ) : (
                <div className="space-y-4">
                  {messages.map((msg) =>
                    msg.role === 'user' ? (
                      <div key={msg.id} className="flex justify-end">
                        <div className="max-w-[85%] rounded-2xl bg-indigo-600 px-4 py-2.5 text-sm text-white shadow-sm">
                          <p className="whitespace-pre-wrap break-words">{msg.content}</p>
                        </div>
                      </div>
                    ) : (
                      <div
                        key={msg.id}
                        className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/50"
                      >
                        {msg.insufficient_evidence ? (
                          <div className="flex items-start gap-2.5 text-sm text-amber-800 dark:text-amber-300">
                            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                            <div>
                              <p className="font-semibold">
                                Insufficient Evidence in Indexed Lectures
                              </p>
                              <p className="mt-1">{msg.missing_information || msg.content}</p>
                            </div>
                          </div>
                        ) : (
                          <>
                            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                              <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-400">
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Grounded Lecture Claims ({msg.verification_status})
                              </span>
                              <span>
                                {msg.provider || 'mock'} ·{' '}
                                {msg.is_external_provider ? 'External (consented)' : 'Local'}
                              </span>
                            </div>

                            <ul className="space-y-2">
                              {msg.grounded_claims.map((claim, idx) => (
                                <li
                                  key={idx}
                                  className="rounded-lg bg-white p-3 text-sm text-slate-800 shadow-xs dark:bg-slate-900 dark:text-slate-200"
                                >
                                  <p className="break-words">{claim.statement}</p>
                                  {claim.citation_ids.length > 0 && (
                                    <div className="mt-2 flex flex-wrap gap-1.5">
                                      {claim.citation_ids.map((cid) => {
                                        const found = msg.citations.find(
                                          (c) => c.citation_id === cid,
                                        );
                                        return (
                                          <button
                                            key={cid}
                                            type="button"
                                            onClick={() => found && setActiveCitation(found)}
                                            className={cn(
                                              'rounded px-2 py-0.5 text-xs font-semibold transition-colors',
                                              activeCitation?.citation_id === cid &&
                                                activeCitation?.chunk_key === found?.chunk_key
                                                ? 'bg-indigo-600 text-white'
                                                : 'bg-indigo-100 text-indigo-700 hover:bg-indigo-200 dark:bg-indigo-950 dark:text-indigo-300',
                                            )}
                                          >
                                            [{cid}]
                                          </button>
                                        );
                                      })}
                                    </div>
                                  )}
                                </li>
                              ))}
                            </ul>

                            {msg.explanatory_notes && (
                              <div className="rounded-lg border border-slate-200 bg-white/80 p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-300">
                                <span className="font-semibold uppercase tracking-wide text-slate-500">
                                  AI Explanatory Synthesis:{' '}
                                </span>
                                {msg.explanatory_notes}
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    ),
                  )}
                </div>
              )}

              {errorMessage && (
                <div
                  role="alert"
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
                >
                  <div className="flex items-center gap-2">
                    <AlertCircle className="h-4 w-4 shrink-0" />
                    <span>{errorMessage}</span>
                  </div>
                  {failedDraft && (
                    <button
                      type="button"
                      onClick={() => submitCurrentQuestion(failedDraft)}
                      className="inline-flex items-center gap-1 rounded bg-rose-700 px-2.5 py-1 text-white hover:bg-rose-800"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Retry
                    </button>
                  )}
                </div>
              )}

              <form
                onSubmit={handleSubmit}
                className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800"
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <select
                    aria-label="Course Scope"
                    value={selectedCourseId}
                    onChange={(e) => setSelectedCourseId(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none sm:w-56 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  >
                    <option value="">All My Courses</option>
                    {projectsQuery.data?.items.map((project) => (
                      <option key={project.id} value={project.id}>
                        {project.title}
                      </option>
                    ))}
                  </select>

                  <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
                    <input
                      type="checkbox"
                      checked={allowExternal}
                      onChange={(e) => setAllowExternal(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                    />
                    Allow external AI (includes relevant chat history)
                  </label>
                </div>

                <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                  <textarea
                    id="rag-question-input"
                    aria-label="Your Question"
                    rows={2}
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={handleKeyDown}
                    placeholder="Ask a question or follow-up (Enter to send, Shift+Enter for new line)..."
                    className="min-w-0 flex-1 resize-none rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                  <button
                    type="submit"
                    disabled={!question.trim() || sendMessageMutation.isPending}
                    className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" />
                    {sendMessageMutation.isPending ? 'Thinking...' : 'Send'}
                  </button>
                </div>
              </form>
            </div>
          </section>

          {/* Citation Inspector */}
          <aside className="order-3 space-y-3 rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:col-span-3 lg:overflow-y-auto dark:border-slate-800/90 dark:bg-slate-900/90 dark:shadow-none">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Citation Inspector
            </h2>
            {!activeCitation ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Select any [E#] citation in an assistant reply to inspect its course, lecture,
                timestamp, and verbatim transcript excerpt.
              </p>
            ) : (
              <div className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-950/60">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-indigo-700 dark:text-indigo-300">
                    [{activeCitation.citation_id}] {activeCitation.course_name || 'Course'}
                  </span>
                  <span className="inline-flex items-center gap-1 text-slate-500">
                    <Clock className="h-3 w-3" />
                    {activeCitation.timestamp_label}
                  </span>
                </div>
                <p className="font-medium text-slate-800 dark:text-slate-200">
                  {activeCitation.lecture_title}
                </p>
                <blockquote className="border-l-2 border-indigo-400 pl-2.5 text-slate-700 dark:text-slate-300">
                  {activeCitation.transcript_excerpt || activeCitation.transcript_text}
                </blockquote>
                {activeCitation.source_id && activeCitation.source_available !== false ? (
                  <Link
                    to={`/sources/${activeCitation.source_id}`}
                    className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                  >
                    Open source transcript
                    <ExternalLink className="h-3 w-3" />
                  </Link>
                ) : (
                  <p className="text-[11px] text-amber-700 dark:text-amber-400">
                    Original source was deleted or is no longer accessible.
                  </p>
                )}
              </div>
            )}
          </aside>
        </div>
      </div>
    </AppShell>
  );
}

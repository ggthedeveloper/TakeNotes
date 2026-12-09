import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowUp, Plus, RefreshCw, Save, Trash2 } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import type {
  LectureNotesDocumentData,
  NotesContentBlock,
  NotesContentBlockType,
  NotesDocument,
  NotesSection,
  NotesUpdatePayload,
} from '@/types/api';

function rebuildToc(sections: NotesSection[]): LectureNotesDocumentData['table_of_contents'] {
  return sections.map((sec, idx) => ({
    section_id: sec.section_id,
    title: sec.title,
    sequence_number: idx + 1,
    start_time: sec.start_time,
    end_time: sec.end_time,
    lecture_title: sec.lecture_title,
  }));
}

export function NotesEditor({
  doc,
  onSave,
  isSaving,
  conflictError,
  onReloadLatest,
}: {
  doc: NotesDocument;
  onSave: (payload: NotesUpdatePayload) => Promise<void>;
  isSaving: boolean;
  conflictError: string | null;
  onReloadLatest: () => void;
}) {
  const [draft, setDraft] = useState<LectureNotesDocumentData | null>(doc.document_content);
  const [changeSummary, setChangeSummary] = useState('Edited notes in studio');
  const [autosaveEnabled, setAutosaveEnabled] = useState(true);
  const [isDirty, setIsDirty] = useState(false);
  const [lastSavedVersion, setLastSavedVersion] = useState<number>(doc.version);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    setDraft(doc.document_content);
    setIsDirty(false);
    setLastSavedVersion(doc.version);
  }, [doc.id, doc.version, doc.document_content]);

  const commitSave = useCallback(
    async (summaryText: string) => {
      if (!draft || isSaving) return;
      const syncedDraft: LectureNotesDocumentData = {
        ...draft,
        table_of_contents: rebuildToc(draft.sections),
      };
      await onSave({
        expected_version: doc.version,
        title: syncedDraft.title,
        document_content: syncedDraft,
        change_summary: summaryText.trim() || 'Manual edit',
      });
      setIsDirty(false);
    },
    [draft, doc.version, isSaving, onSave],
  );

  useEffect(() => {
    if (!autosaveEnabled || !isDirty || conflictError) return;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      void commitSave('Autosaved edits');
    }, 1500);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [autosaveEnabled, isDirty, conflictError, commitSave]);

  if (!draft) {
    return (
      <Alert variant="info" title="No editable content yet">
        Wait for notes generation to complete before editing.
      </Alert>
    );
  }

  const updateDraft = (updater: (prev: LectureNotesDocumentData) => LectureNotesDocumentData) => {
    setDraft((prev) => (prev ? updater(prev) : prev));
    setIsDirty(true);
  };

  const handleMoveSection = (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= draft.sections.length) return;
    updateDraft((prev) => {
      const nextSections = [...prev.sections];
      const [moved] = nextSections.splice(index, 1);
      nextSections.splice(target, 0, moved);
      const renumbered = nextSections.map((sec, i) => ({
        ...sec,
        sequence_number: i + 1,
      }));
      return {
        ...prev,
        sections: renumbered,
        table_of_contents: rebuildToc(renumbered),
      };
    });
  };

  const handleAddSection = () => {
    updateDraft((prev) => {
      const nextSeq = prev.sections.length + 1;
      const newSec: NotesSection = {
        section_id: `custom-sec-${Date.now()}`,
        title: `New Section ${nextSeq}`,
        sequence_number: nextSeq,
        lecture_id: prev.lecture_id ?? null,
        lecture_title: null,
        topic_id: null,
        summary: '',
        start_time: 0,
        end_time: 0,
        covered_concept_ids: [],
        covered_definition_ids: [],
        covered_example_ids: [],
        covered_equation_ids: [],
        blocks: [
          {
            block_id: `blk-${Date.now()}`,
            block_type: 'paragraph',
            title: 'Notes',
            text: '',
            items: [],
            latex: null,
            variables: {},
            steps: [],
            table_headers: [],
            table_rows: [],
            diagram: null,
            solved_problem: null,
            answer: null,
            callout_kind: null,
            evidence_origin: 'supplementary_ai',
            verification_status: null,
            verification_note: null,
            source_references: [],
          },
        ],
        subsections: [],
        source_references: [],
      };
      const sections = [...prev.sections, newSec];
      return {
        ...prev,
        sections,
        table_of_contents: rebuildToc(sections),
      };
    });
  };

  const handleDeleteSection = (index: number) => {
    updateDraft((prev) => {
      const remaining = prev.sections
        .filter((_, idx) => idx !== index)
        .map((sec, idx) => ({ ...sec, sequence_number: idx + 1 }));
      return {
        ...prev,
        sections: remaining,
        table_of_contents: rebuildToc(remaining),
      };
    });
  };

  const handleAddBlock = (secIdx: number, blockType: NotesContentBlockType) => {
    updateDraft((prev) => {
      const nextSections = prev.sections.map((sec, i) => {
        if (i !== secIdx) return sec;
        const newBlock: NotesContentBlock = {
          block_id: `blk-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          block_type: blockType,
          title:
            blockType === 'equation'
              ? 'New Equation'
              : blockType === 'definition'
                ? 'Key Term'
                : blockType === 'professor_observation'
                  ? 'Professor Observation'
                  : 'Note',
          text: '',
          items: blockType === 'bullet_list' ? ['Key point'] : [],
          latex: blockType === 'equation' ? 'x = y' : null,
          variables: {},
          steps: [],
          table_headers: [],
          table_rows: [],
          diagram: null,
          solved_problem: null,
          answer: null,
          callout_kind: blockType === 'callout' ? 'note' : null,
          evidence_origin: 'supplementary_ai',
          verification_status: null,
          verification_note: null,
          source_references: [],
        };
        return { ...sec, blocks: [...sec.blocks, newBlock] };
      });
      return { ...prev, sections: nextSections };
    });
  };

  const handleUpdateBlock = (secIdx: number, blkIdx: number, patch: Partial<NotesContentBlock>) => {
    updateDraft((prev) => ({
      ...prev,
      sections: prev.sections.map((sec, sIdx) =>
        sIdx !== secIdx
          ? sec
          : {
              ...sec,
              blocks: sec.blocks.map((blk, bIdx) => (bIdx !== blkIdx ? blk : { ...blk, ...patch })),
            },
      ),
    }));
  };

  const handleDeleteBlock = (secIdx: number, blkIdx: number) => {
    updateDraft((prev) => ({
      ...prev,
      sections: prev.sections.map((sec, sIdx) =>
        sIdx !== secIdx ? sec : { ...sec, blocks: sec.blocks.filter((_, bIdx) => bIdx !== blkIdx) },
      ),
    }));
  };

  return (
    <div className="space-y-6">
      {conflictError && (
        <Alert variant="error" title="Version Conflict (409)">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>{conflictError}</span>
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={onReloadLatest}
            >
              Reload Latest Version
            </Button>
          </div>
        </Alert>
      )}

      {/* Editor Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-950">
        <div className="flex flex-wrap items-center gap-3">
          <Badge variant={isDirty ? 'amber' : 'emerald'}>
            {isDirty ? 'Unsaved changes' : `Saved v${lastSavedVersion}`}
          </Badge>
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={autosaveEnabled}
              onChange={(e) => setAutosaveEnabled(e.target.checked)}
            />
            Debounced Autosave
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            aria-label="Version change summary"
            type="text"
            value={changeSummary}
            onChange={(e) => setChangeSummary(e.target.value)}
            placeholder="Change summary..."
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          />
          <Button
            size="sm"
            leftIcon={<Save className="h-3.5 w-3.5" />}
            isLoading={isSaving}
            onClick={() => void commitSave(changeSummary)}
          >
            Save Version
          </Button>
        </div>
      </div>

      {/* Document Title & Overview */}
      <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
        <div>
          <label
            htmlFor="editor-doc-title"
            className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500"
          >
            Document Title
          </label>
          <input
            id="editor-doc-title"
            type="text"
            value={draft.title}
            onChange={(e) => updateDraft((p) => ({ ...p, title: e.target.value }))}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-base font-bold text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          />
        </div>
        <div>
          <label
            htmlFor="editor-doc-overview"
            className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500"
          >
            Lecture Overview
          </label>
          <textarea
            id="editor-doc-overview"
            rows={3}
            value={draft.overview}
            onChange={(e) => updateDraft((p) => ({ ...p, overview: e.target.value }))}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          />
        </div>
      </div>

      {/* Editable Sections */}
      <div className="space-y-5">
        {draft.sections.map((section, secIdx) => (
          <div
            key={section.section_id}
            className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-950"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3 dark:border-slate-800">
              <span className="text-xs font-semibold uppercase tracking-wide text-indigo-600 dark:text-indigo-400">
                Section {section.sequence_number}
              </span>
              <div className="flex items-center gap-1.5">
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={secIdx === 0}
                  onClick={() => handleMoveSection(secIdx, -1)}
                  aria-label={`Move section ${section.sequence_number} up`}
                >
                  <ArrowUp className="h-3.5 w-3.5" />
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={secIdx === draft.sections.length - 1}
                  onClick={() => handleMoveSection(secIdx, 1)}
                  aria-label={`Move section ${section.sequence_number} down`}
                >
                  <ArrowDown className="h-3.5 w-3.5" />
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => handleDeleteSection(secIdx)}
                  aria-label={`Delete section ${section.sequence_number}`}
                >
                  <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3">
              <input
                aria-label={`Section ${section.sequence_number} title`}
                type="text"
                value={section.title}
                onChange={(e) =>
                  updateDraft((prev) => ({
                    ...prev,
                    sections: prev.sections.map((s, idx) =>
                      idx === secIdx ? { ...s, title: e.target.value } : s,
                    ),
                  }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
              <textarea
                aria-label={`Section ${section.sequence_number} summary`}
                rows={2}
                value={section.summary}
                onChange={(e) =>
                  updateDraft((prev) => ({
                    ...prev,
                    sections: prev.sections.map((s, idx) =>
                      idx === secIdx ? { ...s, summary: e.target.value } : s,
                    ),
                  }))
                }
                placeholder="Section summary..."
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
              />
            </div>

            <div className="space-y-3">
              {section.blocks.map((block, blkIdx) => (
                <div
                  key={block.block_id}
                  className="space-y-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-900/50"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant="neutral">{block.block_type}</Badge>
                    <button
                      type="button"
                      onClick={() => handleDeleteBlock(secIdx, blkIdx)}
                      aria-label="Delete block"
                      className="text-xs text-rose-600 hover:underline dark:text-rose-400"
                    >
                      Remove Block
                    </button>
                  </div>
                  <input
                    aria-label="Block title"
                    type="text"
                    value={block.title ?? ''}
                    onChange={(e) => handleUpdateBlock(secIdx, blkIdx, { title: e.target.value })}
                    placeholder="Block heading / title..."
                    className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                  {block.block_type === 'equation' && (
                    <input
                      aria-label="Equation LaTeX"
                      type="text"
                      value={block.latex ?? ''}
                      onChange={(e) => handleUpdateBlock(secIdx, blkIdx, { latex: e.target.value })}
                      placeholder="LaTeX formula..."
                      className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs text-indigo-900 dark:border-slate-700 dark:bg-slate-950 dark:text-indigo-200"
                    />
                  )}
                  {block.block_type === 'bullet_list' || block.block_type === 'numbered_list' ? (
                    <textarea
                      aria-label="List items (one per line)"
                      rows={3}
                      value={block.items.join('\n')}
                      onChange={(e) =>
                        handleUpdateBlock(secIdx, blkIdx, {
                          items: e.target.value.split('\n'),
                        })
                      }
                      className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                    />
                  ) : (
                    <textarea
                      aria-label="Block content"
                      rows={3}
                      value={block.text}
                      onChange={(e) => handleUpdateBlock(secIdx, blkIdx, { text: e.target.value })}
                      className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                    />
                  )}
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              {(
                [
                  { type: 'paragraph', label: '+ Paragraph' },
                  { type: 'definition', label: '+ Definition' },
                  { type: 'equation', label: '+ Equation' },
                  { type: 'bullet_list', label: '+ Bullet List' },
                  { type: 'professor_observation', label: '+ Observation' },
                ] as const
              ).map((btn) => (
                <Button
                  key={btn.type}
                  size="sm"
                  variant="secondary"
                  onClick={() => handleAddBlock(secIdx, btn.type)}
                >
                  {btn.label}
                </Button>
              ))}
            </div>
          </div>
        ))}
      </div>

      <Button
        variant="secondary"
        leftIcon={<Plus className="h-4 w-4" />}
        onClick={handleAddSection}
      >
        Add Section
      </Button>
    </div>
  );
}

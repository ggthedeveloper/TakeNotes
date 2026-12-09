import { useState } from 'react';
import {
  AlertTriangle,
  BookMarked,
  CheckCircle2,
  Clock,
  Eye,
  HelpCircle,
  Lightbulb,
  ListChecks,
  Sigma,
} from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import type {
  LectureNotesDocumentData,
  NotesContentBlock,
  NotesVerificationStatus,
} from '@/types/api';

function formatTimestamp(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(whole / 60);
  const secs = whole % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

function VerificationBadge({ status }: { status: NotesVerificationStatus | null | undefined }) {
  if (!status) return null;
  if (status === 'verified') {
    return (
      <Badge variant="emerald">
        <CheckCircle2 className="mr-1 h-3 w-3" />
        Verified
      </Badge>
    );
  }
  if (status === 'conflict') {
    return (
      <Badge variant="amber">
        <AlertTriangle className="mr-1 h-3 w-3" />
        Check Required
      </Badge>
    );
  }
  if (status === 'incomplete') {
    return (
      <Badge variant="amber">
        <HelpCircle className="mr-1 h-3 w-3" />
        Incomplete Steps
      </Badge>
    );
  }
  return <Badge variant="neutral">Symbolic</Badge>;
}

function FlashcardBlock({ block }: { block: NotesContentBlock }) {
  const [revealed, setRevealed] = useState(false);
  return (
    <div className="rounded-xl border border-violet-200 bg-violet-50/50 p-4 dark:border-violet-900/50 dark:bg-violet-950/20">
      <div className="flex items-start justify-between gap-2">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-wide text-violet-700 dark:text-violet-300">
            Revision Flashcard
          </span>
          <p className="mt-1 text-sm font-semibold text-slate-900 dark:text-slate-100">
            {block.title || block.text}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRevealed((r) => !r)}
          className="inline-flex items-center gap-1 rounded-md border border-violet-300 bg-white px-2.5 py-1 text-xs font-medium text-violet-700 hover:bg-violet-50 dark:border-violet-800 dark:bg-slate-900 dark:text-violet-300"
        >
          <Eye className="h-3.5 w-3.5" />
          {revealed ? 'Hide Answer' : 'Reveal Answer'}
        </button>
      </div>
      {revealed && (
        <div className="mt-3 rounded-lg border border-violet-200 bg-white p-3 text-sm text-slate-700 dark:border-violet-900 dark:bg-slate-900 dark:text-slate-200">
          {block.answer || block.text}
        </div>
      )}
    </div>
  );
}

function ContentBlockView({
  block,
  onSeekTimestamp,
}: {
  block: NotesContentBlock;
  onSeekTimestamp?: (startTime: number, segmentIds: string[]) => void;
}) {
  const firstRef = block.source_references[0];
  const refChip = firstRef ? (
    <button
      type="button"
      onClick={() => onSeekTimestamp?.(firstRef.start_time, firstRef.transcript_segment_ids)}
      className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600 hover:bg-indigo-100 hover:text-indigo-700 dark:bg-slate-800 dark:text-slate-300"
      title={firstRef.source_text}
    >
      <Clock className="h-3 w-3" />
      {formatTimestamp(firstRef.start_time)} - {formatTimestamp(firstRef.end_time)}
    </button>
  ) : null;

  if (block.block_type === 'revision_flashcard') {
    return <FlashcardBlock block={block} />;
  }

  if (block.block_type === 'definition') {
    return (
      <div className="rounded-xl border-l-4 border-indigo-500 bg-indigo-50/50 p-4 dark:bg-indigo-950/20">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h5 className="text-sm font-bold text-indigo-950 dark:text-indigo-200">
            {block.title || 'Definition'}
          </h5>
          {refChip}
        </div>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-800 dark:text-slate-200">
          {block.text}
        </p>
      </div>
    );
  }

  if (block.block_type === 'equation') {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sigma className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {block.title || 'Equation'}
            </span>
            <VerificationBadge status={block.verification_status} />
          </div>
          {refChip}
        </div>
        <pre className="mt-2.5 overflow-x-auto rounded-lg bg-white px-3.5 py-2.5 font-mono text-sm text-indigo-900 dark:bg-slate-950 dark:text-indigo-200">
          {block.latex || block.text}
        </pre>
        {Object.keys(block.variables).length > 0 && (
          <div className="mt-2 flex flex-wrap gap-2 text-xs text-slate-600 dark:text-slate-400">
            {Object.entries(block.variables).map(([sym, desc]) => (
              <span key={sym} className="rounded bg-white px-2 py-0.5 dark:bg-slate-800">
                <code>{sym}</code>: {desc}
              </span>
            ))}
          </div>
        )}
        {block.verification_note && (
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
            {block.verification_note}
          </p>
        )}
      </div>
    );
  }

  if (block.block_type === 'derivation') {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-950/60">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {block.title || 'Derivation'}
            </span>
            <VerificationBadge status={block.verification_status} />
          </div>
          {refChip}
        </div>
        <ol className="mt-2.5 list-decimal space-y-1.5 pl-5 text-sm text-slate-700 dark:text-slate-200">
          {block.steps.map((step, i) => (
            <li key={i} className="font-mono text-xs sm:text-sm">
              {step}
            </li>
          ))}
        </ol>
        {block.verification_note && (
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
            {block.verification_note}
          </p>
        )}
      </div>
    );
  }

  if (block.block_type === 'solved_problem' && block.solved_problem) {
    return (
      <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 dark:border-emerald-900/50 dark:bg-emerald-950/20">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-sm font-bold text-emerald-900 dark:text-emerald-200">
              Solved Problem: {block.title || 'Worked Example'}
            </span>
            <VerificationBadge status={block.solved_problem.verification_status} />
          </div>
          {refChip}
        </div>
        <p className="mt-2 text-sm font-medium text-slate-800 dark:text-slate-200">
          {block.solved_problem.problem_statement}
        </p>
        {block.solved_problem.steps.length > 0 && (
          <ol className="mt-2.5 list-decimal space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
            {block.solved_problem.steps.map((step, idx) => (
              <li key={idx}>{step}</li>
            ))}
          </ol>
        )}
        {block.solved_problem.final_answer && (
          <div className="mt-2.5 rounded-lg bg-white px-3 py-2 text-sm font-semibold text-emerald-800 dark:bg-slate-900 dark:text-emerald-300">
            Final Answer: {block.solved_problem.final_answer}
          </div>
        )}
      </div>
    );
  }

  if (block.block_type === 'comparison_table') {
    return (
      <div className="overflow-hidden rounded-xl border border-slate-200 dark:border-slate-800">
        <div className="flex items-center justify-between bg-slate-50 px-4 py-2.5 dark:bg-slate-900">
          <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            {block.title || 'Comparison'}
          </span>
          {refChip}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 dark:border-slate-800 dark:bg-slate-900/40">
                {block.table_headers.map((hdr, i) => (
                  <th
                    key={i}
                    className="px-3.5 py-2 text-xs font-semibold text-slate-700 dark:text-slate-300"
                  >
                    {hdr}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {block.table_rows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {row.map((cell, cIdx) => (
                    <td
                      key={cIdx}
                      className="px-3.5 py-2 text-xs text-slate-700 dark:text-slate-200 sm:text-sm"
                    >
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  if (block.block_type === 'diagram_spec' && block.diagram) {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900/50">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {block.diagram.title}
            </span>
            <Badge variant={block.diagram.is_grounded ? 'emerald' : 'amber'}>
              {block.diagram.is_grounded ? 'Grounded Diagram' : 'Unverified Diagram'}
            </Badge>
          </div>
          {refChip}
        </div>
        <pre className="mt-2.5 overflow-x-auto rounded-lg border border-slate-200 bg-white p-3 font-mono text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200">
          {block.diagram.mermaid_code}
        </pre>
        {block.diagram.caption && (
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">{block.diagram.caption}</p>
        )}
      </div>
    );
  }

  if (block.block_type === 'professor_observation' || block.block_type === 'callout') {
    return (
      <div className="rounded-xl border border-amber-200 bg-amber-50/50 p-4 dark:border-amber-900/50 dark:bg-amber-950/20">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-900 dark:text-amber-200">
            <Lightbulb className="h-4 w-4 shrink-0" />
            {block.title || 'Professor Observation'}
          </div>
          {refChip}
        </div>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-800 dark:text-slate-200">
          {block.text}
        </p>
        {block.items.length > 0 && (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
            {block.items.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        )}
      </div>
    );
  }

  if (block.block_type === 'summary_box') {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900/60">
        <div className="flex items-center justify-between gap-2">
          <h5 className="text-sm font-bold text-slate-900 dark:text-slate-100">
            {block.title || 'Summary'}
          </h5>
          {refChip}
        </div>
        {block.text && (
          <p className="mt-1.5 text-sm text-slate-700 dark:text-slate-200">{block.text}</p>
        )}
        {block.items.length > 0 && (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
            {block.items.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        )}
      </div>
    );
  }

  if (block.block_type === 'bullet_list' || block.block_type === 'numbered_list') {
    const ListTag = block.block_type === 'numbered_list' ? 'ol' : 'ul';
    return (
      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          {block.title && (
            <h5 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {block.title}
            </h5>
          )}
          {refChip}
        </div>
        <ListTag
          className={`space-y-1 pl-5 text-sm leading-relaxed text-slate-700 dark:text-slate-200 ${
            block.block_type === 'numbered_list' ? 'list-decimal' : 'list-disc'
          }`}
        >
          {block.items.map((item, idx) => (
            <li key={idx}>{item}</li>
          ))}
        </ListTag>
      </div>
    );
  }

  if (block.block_type === 'heading') {
    return (
      <div className="flex items-center justify-between gap-2 pt-2">
        <h4 className="text-base font-bold text-slate-900 dark:text-slate-100">
          {block.title || block.text}
        </h4>
        {refChip}
      </div>
    );
  }

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        {block.title && (
          <h5 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {block.title}
          </h5>
        )}
        {refChip}
      </div>
      <p className="text-sm leading-relaxed text-slate-800 dark:text-slate-200">{block.text}</p>
      {block.steps.length > 0 && (
        <ol className="mt-1.5 list-decimal space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
          {block.steps.map((step, i) => (
            <li key={i}>{step}</li>
          ))}
        </ol>
      )}
      {block.answer && (
        <p className="mt-1 text-sm font-medium text-emerald-700 dark:text-emerald-300">
          Answer: {block.answer}
        </p>
      )}
    </div>
  );
}

export function NotesViewer({
  doc,
  onSeekTimestamp,
}: {
  doc: LectureNotesDocumentData;
  onSeekTimestamp?: (startTime: number, segmentIds: string[]) => void;
}) {
  return (
    <div className="space-y-8">
      {/* Header & Overview */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-950">
        <h2 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-50">
          {doc.title}
        </h2>
        {doc.subtitle && (
          <p className="mt-1 text-sm font-medium text-indigo-600 dark:text-indigo-400">
            {doc.subtitle}
          </p>
        )}
        {doc.overview && (
          <p className="mt-4 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
            {doc.overview}
          </p>
        )}
        {doc.learning_objectives.length > 0 && (
          <div className="mt-5 rounded-xl bg-slate-50 p-4 dark:bg-slate-900/70">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
              <ListChecks className="h-4 w-4 text-indigo-500" />
              Learning Objectives
            </h3>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-200">
              {doc.learning_objectives.map((obj, idx) => (
                <li key={idx}>{obj}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Table of Contents */}
      {doc.table_of_contents.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            Table of Contents
          </h3>
          <nav className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {doc.table_of_contents.map((item) => (
              <a
                key={item.section_id}
                href={`#${item.section_id}`}
                className="flex items-center justify-between gap-2 rounded-lg border border-slate-100 px-3 py-2 text-sm text-slate-800 transition hover:border-indigo-200 hover:bg-indigo-50/40 dark:border-slate-800 dark:text-slate-200"
              >
                <span className="truncate font-medium">
                  {item.sequence_number}. {item.title}
                </span>
                <span className="shrink-0 font-mono text-xs text-slate-500">
                  {formatTimestamp(item.start_time)}
                </span>
              </a>
            ))}
          </nav>
        </div>
      )}

      {/* Ordered Sections */}
      <div className="space-y-6">
        {doc.sections.map((section) => (
          <section
            key={section.section_id}
            id={section.section_id}
            className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-950"
          >
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-4 dark:border-slate-800">
              <div className="space-y-1">
                {section.lecture_title && <Badge variant="indigo">{section.lecture_title}</Badge>}
                <h3 className="text-lg font-bold text-slate-900 dark:text-slate-50">
                  {section.sequence_number}. {section.title}
                </h3>
              </div>
              <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1 font-mono text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                <Clock className="h-3.5 w-3.5" />
                {formatTimestamp(section.start_time)} – {formatTimestamp(section.end_time)}
              </span>
            </div>

            {section.summary && (
              <p className="mt-4 text-sm italic text-slate-600 dark:text-slate-300">
                {section.summary}
              </p>
            )}

            <div className="mt-4 space-y-4">
              {section.blocks.map((block) => (
                <ContentBlockView
                  key={block.block_id}
                  block={block}
                  onSeekTimestamp={onSeekTimestamp}
                />
              ))}
            </div>

            {section.subsections.length > 0 && (
              <div className="mt-6 space-y-5 border-t border-slate-100 pt-5 dark:border-slate-800">
                {section.subsections.map((sub) => (
                  <div key={sub.subsection_id} className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <h4 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                        {section.sequence_number}.{sub.sequence_number} {sub.title}
                      </h4>
                      <span className="font-mono text-xs text-slate-400">
                        {formatTimestamp(sub.start_time)}
                      </span>
                    </div>
                    <div className="space-y-3 pl-2 sm:pl-4">
                      {sub.blocks.map((block) => (
                        <ContentBlockView
                          key={block.block_id}
                          block={block}
                          onSeekTimestamp={onSeekTimestamp}
                        />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        ))}
      </div>

      {/* Formula Sheet & Glossary */}
      {(doc.formula_sheet.length > 0 || doc.glossary.length > 0) && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {doc.formula_sheet.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
              <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-slate-100">
                <Sigma className="h-4 w-4 text-indigo-600" />
                Formula Sheet
              </h3>
              <div className="mt-3 space-y-3">
                {doc.formula_sheet.map((f) => (
                  <div
                    key={f.equation_id}
                    className="rounded-lg border border-slate-100 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                        {f.name}
                      </span>
                      <VerificationBadge status={f.verification_status} />
                    </div>
                    <code className="mt-1 block font-mono text-sm text-indigo-900 dark:text-indigo-200">
                      {f.latex}
                    </code>
                  </div>
                ))}
              </div>
            </div>
          )}

          {doc.glossary.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-950">
              <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-slate-100">
                <BookMarked className="h-4 w-4 text-indigo-600" />
                Glossary
              </h3>
              <dl className="mt-3 space-y-3">
                {doc.glossary.map((g) => (
                  <div
                    key={g.definition_id}
                    className="rounded-lg border border-slate-100 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900"
                  >
                    <dt className="text-xs font-bold text-slate-900 dark:text-slate-100">
                      {g.term}
                    </dt>
                    <dd className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                      {g.definition}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

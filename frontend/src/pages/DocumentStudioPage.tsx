import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import {
  Download,
  Eye,
  FileCode2,
  FileDown,
  FileText,
  Image as ImageIcon,
  Layers,
  PenTool,
  RefreshCw,
  Shapes,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import {
  exportKeys,
  useAllNotesForStudio,
  useCleanupExportsMutation,
  useCreateExportMutation,
  useDeleteExportMutation,
  useExportsList,
  usePreviewExportMutation,
} from '@/hooks/useExports';
import { useHandwritingProfilesQuery, useReadyMadeFontsQuery } from '@/hooks/useHandwriting';
import { ApiClientError } from '@/services/apiClient';
import { exportService } from '@/services/exportService';
import type {
  DocumentExport,
  ExportConfiguration,
  ExportFormat,
  ExportOrientation,
  ExportPageSize,
  ExportPdfTheme,
  ExportPreviewResponse,
  HandwritingPageStyle,
  HandwritingPenColor,
  NotesDocument,
} from '@/types/api';
import { formatDate } from '@/utils/formatters';

interface FormatOption {
  id: ExportFormat;
  label: string;
  subtitle: string;
  icon: typeof FileText;
}

const FORMAT_OPTIONS: FormatOption[] = [
  { id: 'pdf', label: 'Professional PDF', subtitle: 'Print-grade themes & TOC', icon: FileDown },
  {
    id: 'handwritten_pdf',
    label: 'Handwritten PDF',
    subtitle: 'Your font or ready-made style',
    icon: PenTool,
  },
  {
    id: 'html',
    label: 'Interactive HTML',
    subtitle: 'Standalone searchable webpage',
    icon: FileCode2,
  },
  { id: 'markdown', label: 'Markdown (.md)', subtitle: 'Headings, math & tables', icon: FileText },
  { id: 'txt', label: 'Plain Text (.txt)', subtitle: 'Clean structured reader', icon: FileText },
  { id: 'png', label: 'PNG Page Images', subtitle: 'Single PNG or ZIP bundle', icon: ImageIcon },
  { id: 'svg', label: 'Vector SVG', subtitle: 'Scalable diagrams & maps', icon: Shapes },
];

const THEME_OPTIONS: { id: ExportPdfTheme; label: string }[] = [
  { id: 'academic', label: 'Academic' },
  { id: 'minimal', label: 'Minimal' },
  { id: 'modern', label: 'Modern' },
  { id: 'exam_notes', label: 'Exam Notes' },
  { id: 'textbook', label: 'Textbook' },
  { id: 'research_notes', label: 'Research Notes' },
];

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function buildDefaultConfig(docId: string, language = 'en'): ExportConfiguration {
  return {
    document_id: docId,
    format: 'pdf',
    theme: 'academic',
    page_size: 'A4',
    orientation: 'portrait',
    custom_width_mm: 210,
    custom_height_mm: 297,
    margins: { top: 20, right: 18, bottom: 20, left: 20 },
    language: language === 'hi' || language === 'hinglish' ? language : 'en',
    handwriting_profile_id: null,
    ready_made_font_id: 'neat_student',
    font_size: 11,
    handwriting_font_size: 26,
    line_spacing: 1.45,
    pen_color: 'blue_ballpoint',
    custom_pen_hex: '#183a8a',
    notebook_style: 'ruled',
    natural_variation_enabled: true,
    dpi: 150,
    include_cover: true,
    include_toc: true,
    include_page_numbers: true,
    include_headers: true,
    include_footers: true,
    include_source_references: true,
    include_formula_sheet: true,
    include_glossary: true,
    section_numbering: true,
    watermark_text: null,
    background_template: 'clean',
    selected_sections: [],
    playlist_separate_lectures: false,
  };
}

export function DocumentStudioPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialDocParam = searchParams.get('documentId') ?? '';

  const queryClient = useQueryClient();
  const notesQuery = useAllNotesForStudio();
  const fontsQuery = useReadyMadeFontsQuery();
  const profilesQuery = useHandwritingProfilesQuery();

  const notesList = useMemo<NotesDocument[]>(
    () => notesQuery.data?.items ?? [],
    [notesQuery.data?.items],
  );
  const requestedDocUnavailable = useMemo(
    () =>
      Boolean(initialDocParam) &&
      !notesQuery.isLoading &&
      !notesList.some((n) => n.id === initialDocParam),
    [initialDocParam, notesList, notesQuery.isLoading],
  );
  const selectedDocId = useMemo(() => {
    if (initialDocParam && notesList.some((n) => n.id === initialDocParam)) {
      return initialDocParam;
    }
    return notesList[0]?.id ?? '';
  }, [initialDocParam, notesList]);

  const activeDoc = useMemo(
    () => notesList.find((n) => n.id === selectedDocId) ?? null,
    [notesList, selectedDocId],
  );

  const [config, setConfig] = useState<ExportConfiguration>(() =>
    buildDefaultConfig(selectedDocId || ''),
  );
  const [preview, setPreview] = useState<ExportPreviewResponse | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [deletingExportId, setDeletingExportId] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedDocId) return;
    setConfig((prev) => ({
      ...prev,
      document_id: selectedDocId,
      language:
        activeDoc?.language === 'hi' || activeDoc?.language === 'hinglish'
          ? activeDoc.language
          : prev.language,
      selected_sections: prev.document_id === selectedDocId ? prev.selected_sections : [],
    }));
  }, [selectedDocId, activeDoc?.language]);

  const exportsQuery = useExportsList(selectedDocId || undefined);
  const createExportMutation = useCreateExportMutation(selectedDocId || undefined);
  const previewMutation = usePreviewExportMutation();
  const deleteExportMutation = useDeleteExportMutation(selectedDocId || undefined);
  const cleanupMutation = useCleanupExportsMutation(selectedDocId || undefined);

  const exportsList = exportsQuery.data?.items ?? [];
  const activeJob = exportsList.find((e) =>
    ['pending', 'queued', 'rendering_export', 'packaging_export'].includes(e.status),
  );
  const latestExport = exportsList[0] ?? null;

  const readyMadeFonts = fontsQuery.data ?? [];
  const customProfiles = (profilesQuery.data?.items ?? []).filter(
    (p) => p.generation_status === 'completed' || p.is_approved,
  );
  const sections = activeDoc?.document_content?.sections ?? [];

  const handleSelectDocument = (docId: string) => {
    setSearchParams(docId ? { documentId: docId } : {});
    setPreview(null);
    setActionError(null);
  };

  const toggleSection = (sectionId: string) => {
    setConfig((prev) => {
      const exists = prev.selected_sections.includes(sectionId);
      const next = exists
        ? prev.selected_sections.filter((id) => id !== sectionId)
        : [...prev.selected_sections, sectionId];
      return { ...prev, selected_sections: next };
    });
  };

  const handlePreview = async () => {
    if (!selectedDocId) return;
    setActionError(null);
    try {
      const res = await previewMutation.mutateAsync({
        ...config,
        document_id: selectedDocId,
      });
      setPreview(res);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Preview generation failed.');
    }
  };

  const handleStartExport = async () => {
    if (!selectedDocId) return;
    setActionError(null);
    try {
      await createExportMutation.mutateAsync({
        ...config,
        document_id: selectedDocId,
      });
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Failed to start export.');
    }
  };

  const handleDownload = async (exp: DocumentExport) => {
    setActionError(null);
    setDownloadingId(exp.id);
    try {
      await exportService.downloadExport(exp.id, exp.file_name ?? undefined);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Download failed.');
    } finally {
      setDownloadingId(null);
    }
  };

  const handleDelete = async (exportId: string) => {
    if (deletingExportId) return;
    setActionError(null);
    setDeletingExportId(exportId);
    try {
      await deleteExportMutation.mutateAsync(exportId);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 404) {
        queryClient.invalidateQueries({ queryKey: exportKeys.list(selectedDocId || undefined) });
        queryClient.invalidateQueries({ queryKey: exportKeys.list(undefined) });
        return;
      }
      setActionError(err instanceof ApiClientError ? err.message : 'Failed to delete export.');
    } finally {
      setDeletingExportId(null);
    }
  };

  const handleCleanup = async () => {
    setActionError(null);
    try {
      await cleanupMutation.mutateAsync();
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Cleanup failed.');
    }
  };

  const isHandwritingFormat = config.format === 'handwritten_pdf' || config.format === 'png';
  const isPdfFormat = config.format === 'pdf' || config.format === 'handwritten_pdf';

  if (notesQuery.isLoading) {
    return (
      <AppShell>
        <Spinner label="Loading Document Studio..." />
      </AppShell>
    );
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-50">
                Document Studio & Multi-Format Export
              </h1>
            </div>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Render print-grade PDFs, personalized handwritten pages, standalone HTML, Markdown,
              TXT, PNG bundles, and SVG diagrams from your generated notes.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {selectedDocId && (
              <Link
                to={`/notes/${selectedDocId}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Open Notes Editor
              </Link>
            )}
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              isLoading={cleanupMutation.isPending}
              onClick={handleCleanup}
            >
              Cleanup Expired
            </Button>
          </div>
        </div>

        {actionError && (
          <Alert variant="error" title="Export Studio Notice">
            {actionError}
          </Alert>
        )}

        {requestedDocUnavailable && (
          <Alert variant="warning" title="Requested Notes Document Unavailable">
            The requested notes document could not be loaded or belongs to another account.
          </Alert>
        )}

        {notesList.length === 0 ? (
          <Card>
            <CardContent className="py-10 text-center">
              <p className="text-sm text-slate-600 dark:text-slate-400">
                No generated notes found yet. Generate notes from a lecture first, then return to
                Document Studio to export them.
              </p>
              <Link
                to="/create"
                className="mt-4 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                Create Notes
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            {/* Left Configuration Column */}
            <div className="space-y-6 xl:col-span-5">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">1. Select Notes Document</CardTitle>
                  <CardDescription>
                    Choose any generated single-lecture or playlist deck.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <label htmlFor="studio-doc-select" className="sr-only">
                    Notes Document
                  </label>
                  <select
                    id="studio-doc-select"
                    value={selectedDocId}
                    onChange={(e) => handleSelectDocument(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                  >
                    {notesList.map((doc) => (
                      <option key={doc.id} value={doc.id}>
                        {doc.title} ({doc.generation_mode} • {doc.language})
                      </option>
                    ))}
                  </select>
                  {activeDoc && (
                    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                      <Badge variant="indigo">{activeDoc.generation_mode}</Badge>
                      <Badge variant="neutral">
                        {activeDoc.document_content?.scope ?? 'lecture'}
                      </Badge>
                      <span>{sections.length} sections</span>
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">2. Export Format</CardTitle>
                  <CardDescription>Pick the target delivery format.</CardDescription>
                </CardHeader>
                <CardContent className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {FORMAT_OPTIONS.map((opt) => {
                    const Icon = opt.icon;
                    const active = config.format === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setConfig((prev) => ({ ...prev, format: opt.id }))}
                        aria-pressed={active}
                        className={`flex items-start gap-2.5 rounded-xl border p-3 text-left transition ${
                          active
                            ? 'border-indigo-600 bg-indigo-50 text-indigo-900 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-100'
                            : 'border-slate-200 hover:border-slate-300 dark:border-slate-800 dark:hover:border-slate-700'
                        }`}
                      >
                        <Icon className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />
                        <div>
                          <div className="text-xs font-semibold">{opt.label}</div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400">
                            {opt.subtitle}
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">3. Layout & Style Options</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4 text-sm">
                  {config.format === 'pdf' && (
                    <div>
                      <label
                        htmlFor="studio-theme"
                        className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                      >
                        PDF Theme
                      </label>
                      <select
                        id="studio-theme"
                        value={config.theme}
                        onChange={(e) =>
                          setConfig((prev) => ({
                            ...prev,
                            theme: e.target.value as ExportPdfTheme,
                          }))
                        }
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
                      >
                        {THEME_OPTIONS.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  {isPdfFormat && (
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label
                          htmlFor="studio-pagesize"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Page Size
                        </label>
                        <select
                          id="studio-pagesize"
                          value={config.page_size}
                          onChange={(e) =>
                            setConfig((prev) => ({
                              ...prev,
                              page_size: e.target.value as ExportPageSize,
                            }))
                          }
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
                        >
                          <option value="A4">A4 (210 × 297 mm)</option>
                          <option value="A5">A5 (148 × 210 mm)</option>
                          <option value="Letter">US Letter</option>
                          <option value="Legal">US Legal</option>
                          <option value="custom">Custom Dimensions</option>
                        </select>
                      </div>
                      <div>
                        <label
                          htmlFor="studio-orientation"
                          className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                        >
                          Orientation
                        </label>
                        <select
                          id="studio-orientation"
                          value={config.orientation}
                          onChange={(e) =>
                            setConfig((prev) => ({
                              ...prev,
                              orientation: e.target.value as ExportOrientation,
                            }))
                          }
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
                        >
                          <option value="portrait">Portrait</option>
                          <option value="landscape">Landscape</option>
                        </select>
                      </div>
                    </div>
                  )}

                  {isPdfFormat && config.page_size === 'custom' && (
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="mb-1 block text-xs font-semibold">Width (mm)</label>
                        <input
                          type="number"
                          min={80}
                          max={500}
                          value={config.custom_width_mm}
                          onChange={(e) =>
                            setConfig((prev) => ({
                              ...prev,
                              custom_width_mm: Number(e.target.value) || 210,
                            }))
                          }
                          className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-semibold">Height (mm)</label>
                        <input
                          type="number"
                          min={80}
                          max={700}
                          value={config.custom_height_mm}
                          onChange={(e) =>
                            setConfig((prev) => ({
                              ...prev,
                              custom_height_mm: Number(e.target.value) || 297,
                            }))
                          }
                          className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
                        />
                      </div>
                    </div>
                  )}

                  {config.format === 'pdf' && (
                    <div className="grid grid-cols-4 gap-2">
                      {(['top', 'right', 'bottom', 'left'] as const).map((side) => (
                        <div key={side}>
                          <label className="mb-1 block text-[11px] font-medium capitalize">
                            {side} mm
                          </label>
                          <input
                            type="number"
                            min={5}
                            max={60}
                            value={config.margins[side]}
                            onChange={(e) =>
                              setConfig((prev) => ({
                                ...prev,
                                margins: {
                                  ...prev.margins,
                                  [side]: Number(e.target.value) || 15,
                                },
                              }))
                            }
                            className="w-full rounded-lg border border-slate-300 px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                          />
                        </div>
                      ))}
                    </div>
                  )}

                  {isHandwritingFormat && (
                    <div className="space-y-3 rounded-xl border border-indigo-200/80 bg-indigo-50/40 p-3 dark:border-indigo-900 dark:bg-indigo-950/20">
                      <div className="text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                        Handwriting Engine Options
                      </div>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <div>
                          <label className="mb-1 block text-xs font-medium">
                            Personal Handwriting Profile
                          </label>
                          <select
                            value={config.handwriting_profile_id ?? ''}
                            onChange={(e) =>
                              setConfig((prev) => ({
                                ...prev,
                                handwriting_profile_id: e.target.value || null,
                              }))
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                          >
                            <option value="">Use Ready-Made Style</option>
                            {customProfiles.map((prof) => (
                              <option key={prof.id} value={prof.id}>
                                {prof.profile_name} ({prof.language})
                              </option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label className="mb-1 block text-xs font-medium">
                            Ready-Made Handwriting Font
                          </label>
                          <select
                            value={config.ready_made_font_id}
                            disabled={Boolean(config.handwriting_profile_id)}
                            onChange={(e) =>
                              setConfig((prev) => ({
                                ...prev,
                                ready_made_font_id: e.target.value,
                              }))
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900"
                          >
                            {readyMadeFonts.length > 0 ? (
                              readyMadeFonts.map((f) => (
                                <option key={f.font_id} value={f.font_id}>
                                  {f.font_name}
                                </option>
                              ))
                            ) : (
                              <>
                                <option value="neat_student">Neat Student</option>
                                <option value="academic_cursive">Academic Cursive</option>
                                <option value="exam_revision">Exam Revision</option>
                                <option value="clean_devanagari">Clean Devanagari</option>
                              </>
                            )}
                          </select>
                        </div>
                        <div>
                          <label className="mb-1 block text-xs font-medium">Pen Ink Color</label>
                          <select
                            value={config.pen_color}
                            onChange={(e) =>
                              setConfig((prev) => ({
                                ...prev,
                                pen_color: e.target.value as HandwritingPenColor,
                              }))
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                          >
                            <option value="blue_ballpoint">Blue Ballpoint</option>
                            <option value="black_ink">Black Ink</option>
                            <option value="red_pen">Red Pen</option>
                            <option value="green_pen">Green Pen</option>
                          </select>
                        </div>
                        <div>
                          <label className="mb-1 block text-xs font-medium">Notebook Style</label>
                          <select
                            value={config.notebook_style}
                            onChange={(e) =>
                              setConfig((prev) => ({
                                ...prev,
                                notebook_style: e.target.value as HandwritingPageStyle,
                              }))
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                          >
                            <option value="ruled">Ruled Notebook</option>
                            <option value="plain">Plain White Sheet</option>
                            <option value="grid">Grid Paper</option>
                            <option value="dotted">Dotted Journal</option>
                          </select>
                        </div>
                      </div>

                      {config.format === 'png' && (
                        <div>
                          <label className="mb-1 block text-xs font-medium">
                            PNG Resolution ({config.dpi} DPI)
                          </label>
                          <input
                            type="range"
                            min={96}
                            max={300}
                            step={12}
                            value={config.dpi}
                            onChange={(e) =>
                              setConfig((prev) => ({
                                ...prev,
                                dpi: Number(e.target.value),
                              }))
                            }
                            className="w-full"
                          />
                        </div>
                      )}
                    </div>
                  )}

                  <div className="grid grid-cols-2 gap-2 text-xs">
                    {[
                      ['include_cover', 'Cover Page'],
                      ['include_toc', 'Table of Contents'],
                      ['include_page_numbers', 'Page Numbers'],
                      ['section_numbering', 'Section Numbers'],
                      ['include_source_references', 'Timestamps'],
                      ['include_formula_sheet', 'Formula Sheet'],
                      ['include_glossary', 'Glossary'],
                      ['playlist_separate_lectures', 'Playlist Lecture ZIP'],
                    ].map(([key, label]) => (
                      <label key={key} className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={Boolean(config[key as keyof ExportConfiguration])}
                          onChange={(e) =>
                            setConfig((prev) => ({ ...prev, [key]: e.target.checked }))
                          }
                        />
                        <span>{label}</span>
                      </label>
                    ))}
                  </div>

                  <div>
                    <label
                      htmlFor="studio-watermark"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300"
                    >
                      Optional Watermark
                    </label>
                    <input
                      id="studio-watermark"
                      type="text"
                      maxLength={60}
                      placeholder="e.g. Exam Prep — CS 101"
                      value={config.watermark_text ?? ''}
                      onChange={(e) =>
                        setConfig((prev) => ({
                          ...prev,
                          watermark_text: e.target.value || null,
                        }))
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                    />
                  </div>

                  {sections.length > 0 && (
                    <div className="space-y-1.5 border-t border-slate-200 pt-3 dark:border-slate-800">
                      <div className="flex items-center justify-between text-xs font-semibold">
                        <span className="inline-flex items-center gap-1">
                          <Layers className="h-3.5 w-3.5" />
                          Filter Sections ({config.selected_sections.length || 'All'})
                        </span>
                        {config.selected_sections.length > 0 && (
                          <button
                            type="button"
                            onClick={() =>
                              setConfig((prev) => ({ ...prev, selected_sections: [] }))
                            }
                            className="text-indigo-600 hover:underline dark:text-indigo-400"
                          >
                            Select all
                          </button>
                        )}
                      </div>
                      <div className="max-h-36 space-y-1 overflow-y-auto pr-1 text-xs">
                        {sections.map((sec) => (
                          <label key={sec.section_id} className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              checked={config.selected_sections.includes(sec.section_id)}
                              onChange={() => toggleSection(sec.section_id)}
                            />
                            <span className="truncate">
                              {sec.sequence_number}. {sec.title}
                            </span>
                          </label>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2 pt-2">
                    <Button
                      variant="secondary"
                      leftIcon={<Eye className="h-4 w-4" />}
                      isLoading={previewMutation.isPending}
                      onClick={handlePreview}
                    >
                      Preview Output
                    </Button>
                    <Button
                      variant="primary"
                      leftIcon={<FileDown className="h-4 w-4" />}
                      isLoading={createExportMutation.isPending}
                      onClick={handleStartExport}
                    >
                      Generate Export
                    </Button>
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* Right Preview & History Column */}
            <div className="space-y-6 xl:col-span-7">
              {activeJob && (
                <Card>
                  <CardContent className="space-y-2 py-4">
                    <div className="flex items-center justify-between text-sm font-medium">
                      <span>Export in progress ({activeJob.format})</span>
                      <span>{activeJob.progress}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                      <div
                        className="h-full bg-indigo-600 transition-all"
                        style={{ width: `${Math.max(8, activeJob.progress)}%` }}
                      />
                    </div>
                  </CardContent>
                </Card>
              )}

              {latestExport && latestExport.status === 'failed' && (
                <Alert variant="error" title="Latest export failed">
                  {latestExport.error_message || 'Rendering failed. Please try another option.'}
                </Alert>
              )}

              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <CardTitle className="text-base">Live Format Preview</CardTitle>
                      <CardDescription>
                        Inspect rendered first page, HTML markup, or structured text before saving.
                      </CardDescription>
                    </div>
                    {preview && <Badge variant="indigo">{preview.page_count} page(s)</Badge>}
                  </div>
                </CardHeader>
                <CardContent>
                  {previewMutation.isPending ? (
                    <Spinner label="Generating live preview..." />
                  ) : preview ? (
                    <div className="space-y-3">
                      {preview.warnings.length > 0 && (
                        <Alert variant="warning" title="Preview Notes">
                          {preview.warnings.join(' • ')}
                        </Alert>
                      )}
                      {preview.preview_base64 ? (
                        <div className="overflow-auto rounded-lg border border-slate-200 bg-slate-100 p-3 dark:border-slate-800 dark:bg-slate-900">
                          <img
                            src={`data:image/png;base64,${preview.preview_base64}`}
                            alt="Document Studio Page Preview"
                            className="mx-auto max-h-[520px] rounded shadow"
                          />
                        </div>
                      ) : preview.mime_type.includes('html') && preview.content_text ? (
                        <iframe
                          title="Standalone HTML Export Preview"
                          sandbox="allow-scripts"
                          srcDoc={preview.content_text}
                          className="h-[460px] w-full rounded-lg border border-slate-200 bg-white dark:border-slate-800"
                        />
                      ) : (
                        <pre className="max-h-[460px] overflow-auto rounded-lg border border-slate-200 bg-slate-950 p-4 text-xs text-slate-100 dark:border-slate-800">
                          {preview.content_text}
                        </pre>
                      )}
                    </div>
                  ) : (
                    <div className="rounded-xl border border-dashed border-slate-300 px-6 py-12 text-center text-sm text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      Click <strong>Preview Output</strong> to inspect your selected format and
                      styling, or click <strong>Generate Export</strong> to create a downloadable
                      file.
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Export History</CardTitle>
                  <CardDescription>
                    Generated exports stored privately for your account. Downloads unlock once
                    rendering completes.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {exportsQuery.isLoading ? (
                    <Spinner label="Loading export history..." />
                  ) : exportsList.length === 0 ? (
                    <p className="text-sm text-slate-500 dark:text-slate-400">
                      No exports created for this document yet.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {exportsList.map((exp) => {
                        const completed = exp.status === 'completed';
                        return (
                          <div
                            key={exp.id}
                            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-3 dark:border-slate-800"
                          >
                            <div className="min-w-0 flex-1 space-y-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="break-all text-sm font-semibold text-slate-900 dark:text-slate-100">
                                  {exp.file_name || `${exp.format} export`}
                                </span>
                                <Badge
                                  variant={
                                    completed
                                      ? 'emerald'
                                      : exp.status === 'failed'
                                        ? 'neutral'
                                        : 'amber'
                                  }
                                >
                                  {exp.status}
                                </Badge>
                                <Badge variant="indigo">{exp.format}</Badge>
                              </div>
                              <div className="text-xs text-slate-500 dark:text-slate-400">
                                {exp.page_count} page(s) • {formatBytes(exp.file_size)} •{' '}
                                {formatDate(exp.created_at)}
                              </div>
                            </div>

                            <div className="flex items-center gap-2">
                              <Button
                                size="sm"
                                variant="primary"
                                disabled={!completed}
                                isLoading={downloadingId === exp.id}
                                leftIcon={<Download className="h-3.5 w-3.5" />}
                                onClick={() => handleDownload(exp)}
                              >
                                Download
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                isLoading={deletingExportId === exp.id}
                                disabled={deletingExportId !== null}
                                leftIcon={<Trash2 className="h-3.5 w-3.5 text-rose-500" />}
                                onClick={() => void handleDelete(exp.id)}
                                aria-label={`Delete export ${exp.file_name ?? exp.id}`}
                              >
                                Delete
                              </Button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

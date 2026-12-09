import { useState } from 'react';
import {
  Download,
  ExternalLink,
  Eye,
  FileCode2,
  FileDown,
  FileText,
  Image as ImageIcon,
  PenTool,
  Shapes,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import {
  useCreateExportMutation,
  useExportsList,
  usePreviewExportMutation,
} from '@/hooks/useExports';
import { ApiClientError } from '@/services/apiClient';
import { exportService } from '@/services/exportService';
import type {
  DocumentExport,
  ExportConfiguration,
  ExportFormat,
  ExportPreviewResponse,
} from '@/types/api';

const FORMAT_CARDS: {
  id: ExportFormat;
  label: string;
  description: string;
  icon: typeof FileDown;
}[] = [
  {
    id: 'pdf',
    label: 'Professional PDF',
    description: 'Print-ready academic layout',
    icon: FileDown,
  },
  {
    id: 'handwritten_pdf',
    label: 'Handwritten PDF',
    description: 'Ruled notebook handwritten pages',
    icon: PenTool,
  },
  { id: 'png', label: 'PNG Pages', description: 'Crisp image pages / ZIP bundle', icon: ImageIcon },
  {
    id: 'html',
    label: 'Interactive HTML',
    description: 'Offline standalone webpage',
    icon: FileCode2,
  },
  {
    id: 'markdown',
    label: 'Markdown (.md)',
    description: 'Headings, math & tables',
    icon: FileText,
  },
  {
    id: 'txt',
    label: 'Plain Text (.txt)',
    description: 'Universal clean study text',
    icon: FileText,
  },
  { id: 'svg', label: 'Vector SVG', description: 'Scalable diagram sheets', icon: Shapes },
];

function buildDemoExportConfig(documentId: string, format: ExportFormat): ExportConfiguration {
  return {
    document_id: documentId,
    format,
    theme: 'academic',
    page_size: 'A4',
    orientation: 'portrait',
    custom_width_mm: 210,
    custom_height_mm: 297,
    margins: { top: 20, right: 18, bottom: 20, left: 20 },
    language: 'en',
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

export function DemoExportShowcase({
  documentId,
  documentTitle,
}: {
  documentId: string;
  documentTitle: string;
}) {
  const [selectedFormat, setSelectedFormat] = useState<ExportFormat>('pdf');
  const [preview, setPreview] = useState<ExportPreviewResponse | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  const previewMutation = usePreviewExportMutation();
  const createExportMutation = useCreateExportMutation(documentId);
  const exportsQuery = useExportsList(documentId);

  const exportsList = exportsQuery.data?.items ?? [];
  const activeJob = exportsList.find((e) =>
    ['pending', 'queued', 'rendering_export', 'packaging_export'].includes(e.status),
  );

  const handlePreview = async () => {
    setActionError(null);
    try {
      const result = await previewMutation.mutateAsync(
        buildDemoExportConfig(documentId, selectedFormat),
      );
      setPreview(result);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError ? err.message : 'Unable to generate export preview.',
      );
    }
  };

  const handleExport = async () => {
    setActionError(null);
    try {
      await createExportMutation.mutateAsync(buildDemoExportConfig(documentId, selectedFormat));
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Unable to create export.');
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

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Target Demo Notes: {documentTitle}
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            All 7 export formats render and download locally using TakeNotes&apos;s Document Studio
            engine.
          </p>
        </div>
        <Link to={`/studio?documentId=${documentId}`}>
          <Button
            size="sm"
            variant="secondary"
            rightIcon={<ExternalLink className="h-3.5 w-3.5" />}
          >
            Open Full Document Studio
          </Button>
        </Link>
      </div>

      {actionError && (
        <Alert variant="error" title="Export Showcase Error">
          {actionError}
        </Alert>
      )}

      {/* All 7 Format Cards */}
      <div
        className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4"
        role="group"
        aria-label="Export Formats"
      >
        {FORMAT_CARDS.map((fmt) => {
          const Icon = fmt.icon;
          const active = selectedFormat === fmt.id;
          return (
            <button
              key={fmt.id}
              type="button"
              onClick={() => {
                setSelectedFormat(fmt.id);
                setPreview(null);
              }}
              aria-pressed={active}
              className={`flex items-start gap-2.5 rounded-xl border p-3 text-left transition ${
                active
                  ? 'border-indigo-600 bg-indigo-50 text-indigo-950 ring-1 ring-indigo-500/30 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-100'
                  : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900'
              }`}
            >
              <Icon
                className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400"
                aria-hidden="true"
              />
              <div>
                <div className="text-xs font-semibold">{fmt.label}</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400">
                  {fmt.description}
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Preview & Export Triggers */}
      <div className="flex flex-wrap items-center gap-2.5">
        <Button
          variant="secondary"
          leftIcon={<Eye className="h-4 w-4" />}
          isLoading={previewMutation.isPending}
          onClick={() => void handlePreview()}
        >
          Preview Format ({selectedFormat})
        </Button>
        <Button
          variant="primary"
          leftIcon={<FileDown className="h-4 w-4" />}
          isLoading={createExportMutation.isPending}
          onClick={() => void handleExport()}
        >
          Export &amp; Prepare Download ({selectedFormat})
        </Button>
      </div>

      {activeJob && (
        <Card>
          <CardContent className="space-y-2 py-4">
            <div className="flex items-center justify-between text-xs font-medium">
              <span>Rendering {activeJob.format} export...</span>
              <span>{activeJob.progress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <div
                className="h-full bg-indigo-600 transition-all"
                style={{ width: `${Math.max(10, activeJob.progress)}%` }}
              />
            </div>
          </CardContent>
        </Card>
      )}

      {/* Live Preview Panel */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="text-base">Format Preview</CardTitle>
            {preview && (
              <Badge variant="indigo">
                {preview.format} &bull; {preview.page_count} page(s)
              </Badge>
            )}
          </div>
          <CardDescription>
            Preview before saving an actual downloadable file to private local storage.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {previewMutation.isPending ? (
            <Spinner label="Rendering format preview..." />
          ) : preview ? (
            preview.preview_base64 ? (
              <div className="overflow-auto rounded-lg border border-slate-200 bg-slate-100 p-3 dark:border-slate-800 dark:bg-slate-900">
                <img
                  src={`data:image/png;base64,${preview.preview_base64}`}
                  alt={`Preview for ${preview.format}`}
                  className="mx-auto max-h-[420px] rounded shadow"
                />
              </div>
            ) : preview.mime_type.includes('html') && preview.content_text ? (
              <iframe
                title="Sandboxed HTML Export Preview"
                sandbox="allow-scripts"
                srcDoc={preview.content_text}
                className="h-[380px] w-full rounded-lg border border-slate-200 bg-white dark:border-slate-800"
              />
            ) : (
              <pre className="max-h-[380px] overflow-auto rounded-lg border border-slate-200 bg-slate-950 p-4 text-xs text-slate-100 dark:border-slate-800">
                {preview.content_text}
              </pre>
            )
          ) : (
            <p className="rounded-lg border border-dashed border-slate-300 px-4 py-8 text-center text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
              Select any of the 7 formats above and click <strong>Preview Format</strong> or{' '}
              <strong>Export &amp; Prepare Download</strong>.
            </p>
          )}
        </CardContent>
      </Card>

      {/* Real Generated Files & Downloads */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-base">
            Generated Demo Downloads ({exportsList.length})
          </CardTitle>
          <CardDescription>
            Real files rendered locally and served with ownership checks and verified filenames.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {exportsQuery.isLoading ? (
            <Spinner label="Loading demo exports..." />
          ) : exportsList.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No exports generated yet for this demo notes document. Click{' '}
              <strong>Export &amp; Prepare Download</strong> above to create one.
            </p>
          ) : (
            <div className="space-y-2.5">
              {exportsList.map((exp) => {
                const isDone = exp.status === 'completed';
                return (
                  <div
                    key={exp.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-3 dark:border-slate-800"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="break-all text-xs font-semibold text-slate-900 sm:text-sm dark:text-slate-100">
                          {exp.file_name || `${exp.format}_export`}
                        </span>
                        <Badge variant={isDone ? 'emerald' : 'amber'}>{exp.status}</Badge>
                        <Badge variant="indigo">{exp.format}</Badge>
                      </div>
                      {exp.file_size ? (
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          {(exp.file_size / 1024).toFixed(1)} KB &bull;{' '}
                          {exp.mime_type || 'application/octet-stream'}
                        </p>
                      ) : null}
                      {exp.error_message && (
                        <p className="text-xs text-rose-600 dark:text-rose-400">
                          {exp.error_message}
                        </p>
                      )}
                    </div>
                    {isDone && (
                      <Button
                        size="sm"
                        leftIcon={<Download className="h-3.5 w-3.5" />}
                        isLoading={downloadingId === exp.id}
                        onClick={() => void handleDownload(exp)}
                      >
                        Download
                      </Button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

import { useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, Download, PenTool, Sliders, Sparkles } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import {
  useAuthImageUrl,
  useDocumentRendersQuery,
  useHandwritingJobQuery,
  useHandwritingProfilesQuery,
  useReadyMadeFontsQuery,
  useRenderNotesMutation,
} from '@/hooks/useHandwriting';
import { ApiClientError } from '@/services/apiClient';
import { fetchAuthenticatedBlob } from '@/services/handwritingService';
import type {
  HandwritingPageSize,
  HandwritingPageStyle,
  HandwritingPenColor,
  HandwritingRenderConfig,
} from '@/types/api';

const DEFAULT_CONFIG: HandwritingRenderConfig = {
  font_id: 'neat_student',
  profile_id: null,
  page_style: 'ruled',
  page_size: 'A4',
  orientation: 'portrait',
  pen_color: 'blue_ballpoint',
  custom_pen_hex: '#183a8a',
  heading_color_hex: '#1e1b4b',
  highlight_color_hex: '#fef08a',
  font_size: 26,
  line_spacing: 1.45,
  letter_spacing: 0.0,
  word_spacing: 1.0,
  left_margin_px: 110,
  right_margin_px: 64,
  top_margin_px: 95,
  bottom_margin_px: 80,
  natural_variation_enabled: true,
  baseline_variation: 1.2,
  rotation_jitter_deg: 0.45,
  ink_density: 0.92,
  underline_headings: true,
  highlight_definitions: true,
  hand_drawn_diagrams: true,
  deterministic_seed: 42,
};

export function HandwrittenStudioPanel({ documentId }: { documentId: string }) {
  const fontsQuery = useReadyMadeFontsQuery();
  const profilesQuery = useHandwritingProfilesQuery();
  const rendersQuery = useDocumentRendersQuery(documentId);
  const renderMutation = useRenderNotesMutation(documentId);

  const [mode, setMode] = useState<'ready_made' | 'personal'>('ready_made');
  const [config, setConfig] = useState<HandwritingRenderConfig>(DEFAULT_CONFIG);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [selectedRenderId, setSelectedRenderId] = useState<string | null>(null);
  const [pageNumber, setPageNumber] = useState(1);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const jobQuery = useHandwritingJobQuery(activeJobId);
  const readyFonts = fontsQuery.data ?? [];
  const personalProfiles = (profilesQuery.data?.items ?? []).filter(
    (p) => p.generation_status === 'completed' || p.current_version > 0,
  );
  const renders = useMemo(() => rendersQuery.data ?? [], [rendersQuery.data]);

  useEffect(() => {
    if (!selectedRenderId && renders.length > 0) {
      setSelectedRenderId(renders[0].id);
      setPageNumber(1);
    }
  }, [renders, selectedRenderId]);

  useEffect(() => {
    if (jobQuery.data?.status === 'completed') {
      void rendersQuery.refetch();
      if (jobQuery.data.render_id) {
        setSelectedRenderId(jobQuery.data.render_id);
        setPageNumber(1);
      }
    }
  }, [jobQuery.data, rendersQuery]);

  const activeRender = renders.find((r) => r.id === selectedRenderId) ?? renders[0] ?? null;
  const pageImagePath =
    activeRender && activeRender.status === 'completed' && activeRender.page_count >= pageNumber
      ? `/handwriting/renders/${activeRender.id}/pages/${pageNumber}`
      : null;
  const pageImageUrl = useAuthImageUrl(pageImagePath);

  const handleRender = async () => {
    setErrorMsg(null);
    const payload: HandwritingRenderConfig = {
      ...config,
      profile_id: mode === 'personal' ? config.profile_id : null,
      font_id: mode === 'personal' ? 'custom' : config.font_id,
    };
    if (mode === 'personal' && !payload.profile_id) {
      setErrorMsg('Please select a compiled My Handwriting profile first.');
      return;
    }
    try {
      const res = await renderMutation.mutateAsync(payload);
      setActiveJobId(res.job.id);
      setSelectedRenderId(res.render.id);
      setPageNumber(1);
    } catch (err) {
      setErrorMsg(
        err instanceof ApiClientError ? err.message : 'Failed to start handwriting render.',
      );
    }
  };

  const handleDownloadPdf = async () => {
    if (!activeRender) return;
    try {
      const blob = await fetchAuthenticatedBlob(`/handwriting/renders/${activeRender.id}/pdf`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `handwritten_notes_${activeRender.id}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setErrorMsg('Unable to download rendered PDF.');
    }
  };

  return (
    <div className="space-y-6">
      {errorMsg && (
        <Alert variant="error" title="Handwriting Renderer Error">
          {errorMsg}
        </Alert>
      )}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Sliders className="h-4 w-4 text-indigo-600" />
                Handwritten Page &amp; Style Studio
              </CardTitle>
              <CardDescription>
                Render your exact Phase 4 notes using ready-made fonts or your personal compiled
                handwriting font.
              </CardDescription>
            </div>
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
              <button
                type="button"
                onClick={() => setMode('ready_made')}
                className={`rounded-md px-3 py-1 text-xs font-medium ${
                  mode === 'ready_made'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 dark:text-slate-300'
                }`}
              >
                Ready-Made Fonts
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('personal');
                  if (!config.profile_id && personalProfiles.length > 0) {
                    setConfig((p) => ({ ...p, profile_id: personalProfiles[0].id }));
                  }
                }}
                className={`inline-flex items-center gap-1 rounded-md px-3 py-1 text-xs font-medium ${
                  mode === 'personal'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 dark:text-slate-300'
                }`}
              >
                <PenTool className="h-3.5 w-3.5" />
                My Handwriting ({personalProfiles.length})
              </button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {mode === 'ready_made' ? (
              <div>
                <label
                  htmlFor="hw-font-select"
                  className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Handwriting Style
                </label>
                <select
                  id="hw-font-select"
                  value={config.font_id}
                  onChange={(e) => setConfig((p) => ({ ...p, font_id: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                >
                  {readyFonts.map((f) => (
                    <option key={f.font_id} value={f.font_id}>
                      {f.font_name} ({f.supported_languages.join('/')})
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div>
                <label
                  htmlFor="hw-profile-select"
                  className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Personal Profile
                </label>
                <select
                  id="hw-profile-select"
                  value={config.profile_id ?? ''}
                  onChange={(e) => setConfig((p) => ({ ...p, profile_id: e.target.value }))}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                >
                  {personalProfiles.length === 0 && (
                    <option value="">No compiled profiles yet</option>
                  )}
                  {personalProfiles.map((prof) => (
                    <option key={prof.id} value={prof.id}>
                      {prof.profile_name} (v{prof.current_version} ·{' '}
                      {Math.round((prof.glyph_coverage?.coverage_ratio ?? 0) * 100)}%)
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label
                htmlFor="hw-paper-style"
                className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Notebook Paper
              </label>
              <select
                id="hw-paper-style"
                value={config.page_style}
                onChange={(e) =>
                  setConfig((p) => ({
                    ...p,
                    page_style: e.target.value as HandwritingPageStyle,
                  }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                <option value="ruled">Ruled Notebook</option>
                <option value="plain">Plain White</option>
                <option value="grid">Grid / Graph</option>
                <option value="dotted">Dotted Journal</option>
                <option value="custom">Custom Ruling</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="hw-pen-color"
                className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Pen Ink
              </label>
              <select
                id="hw-pen-color"
                value={config.pen_color}
                onChange={(e) =>
                  setConfig((p) => ({
                    ...p,
                    pen_color: e.target.value as HandwritingPenColor,
                  }))
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                <option value="blue_ballpoint">Blue Ballpoint</option>
                <option value="black_ink">Black Ink</option>
                <option value="red_pen">Red Pen</option>
                <option value="green_pen">Green Pen</option>
                <option value="custom">Custom Color</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="hw-page-size"
                className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Page Size &amp; Orientation
              </label>
              <div className="flex gap-1.5">
                <select
                  id="hw-page-size"
                  value={config.page_size}
                  onChange={(e) =>
                    setConfig((p) => ({
                      ...p,
                      page_size: e.target.value as HandwritingPageSize,
                    }))
                  }
                  className="w-1/2 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                >
                  <option value="A4">A4</option>
                  <option value="Letter">Letter</option>
                  <option value="custom">Custom</option>
                </select>
                <select
                  aria-label="Page orientation"
                  value={config.orientation}
                  onChange={(e) =>
                    setConfig((p) => ({
                      ...p,
                      orientation: e.target.value as 'portrait' | 'landscape',
                    }))
                  }
                  className="w-1/2 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                >
                  <option value="portrait">Portrait</option>
                  <option value="landscape">Landscape</option>
                </select>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 rounded-xl bg-slate-50 p-4 sm:grid-cols-3 dark:bg-slate-900/60">
            <div>
              <label
                htmlFor="hw-font-size"
                className="mb-1 flex justify-between text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                <span>Font Size</span>
                <span>{config.font_size}px</span>
              </label>
              <input
                id="hw-font-size"
                type="range"
                min={18}
                max={40}
                value={config.font_size}
                onChange={(e) => setConfig((p) => ({ ...p, font_size: Number(e.target.value) }))}
                className="w-full"
              />
            </div>
            <div>
              <label
                htmlFor="hw-line-spacing"
                className="mb-1 flex justify-between text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                <span>Line Spacing</span>
                <span>{config.line_spacing.toFixed(2)}x</span>
              </label>
              <input
                id="hw-line-spacing"
                type="range"
                min={1.15}
                max={2.1}
                step={0.05}
                value={config.line_spacing}
                onChange={(e) => setConfig((p) => ({ ...p, line_spacing: Number(e.target.value) }))}
                className="w-full"
              />
            </div>
            <div className="flex flex-col justify-center gap-2 text-xs text-slate-700 dark:text-slate-200">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={config.natural_variation_enabled}
                  onChange={(e) =>
                    setConfig((p) => ({ ...p, natural_variation_enabled: e.target.checked }))
                  }
                />
                Natural Handwriting Variation
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={config.hand_drawn_diagrams}
                  onChange={(e) =>
                    setConfig((p) => ({ ...p, hand_drawn_diagrams: e.target.checked }))
                  }
                />
                Hand-Drawn Diagram Styling
              </label>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <Button
              leftIcon={<Sparkles className="h-4 w-4" />}
              isLoading={renderMutation.isPending}
              onClick={handleRender}
            >
              Render Handwritten Notes
            </Button>

            {jobQuery.data && (
              <div className="flex items-center gap-2 text-xs">
                <Badge variant={jobQuery.data.status === 'completed' ? 'emerald' : 'indigo'}>
                  {jobQuery.data.status}
                </Badge>
                <span>{jobQuery.data.progress}%</span>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Rendered Page Viewer */}
      {rendersQuery.isLoading && <Spinner label="Loading handwritten renders..." />}

      {activeRender && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle className="text-base">
                  Rendered Preview ({activeRender.font_id})
                </CardTitle>
                <CardDescription>
                  {activeRender.page_count} page(s) &bull;{' '}
                  {activeRender.fallback_report?.math_expressions_rendered ?? 0} math expression(s)
                  &bull; {activeRender.fallback_report?.diagrams_rendered ?? 0} diagram(s)
                </CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {activeRender.page_count > 1 && (
                  <div className="flex items-center gap-1.5">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={pageNumber <= 1}
                      onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
                      aria-label="Previous rendered page"
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </Button>
                    <span className="text-xs font-medium">
                      Page {pageNumber} of {activeRender.page_count}
                    </span>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={pageNumber >= activeRender.page_count}
                      onClick={() => setPageNumber((p) => Math.min(activeRender.page_count, p + 1))}
                      aria-label="Next rendered page"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </Button>
                  </div>
                )}
                {activeRender.status === 'completed' && (
                  <Button
                    size="sm"
                    variant="secondary"
                    leftIcon={<Download className="h-3.5 w-3.5" />}
                    onClick={() => void handleDownloadPdf()}
                  >
                    Download PDF
                  </Button>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {(activeRender.fallback_report?.fallback_glyph_events ?? 0) > 0 && (
              <Alert variant="info" title="Explicit Font Fallback Used">
                Rendered {activeRender.fallback_report.fallback_glyph_events} glyph occurrence(s)
                using{' '}
                {(activeRender.fallback_report.fallback_fonts_used ?? []).join(', ') ||
                  'fallback script font'}{' '}
                where characters were absent from the primary font.
              </Alert>
            )}

            {activeRender.status !== 'completed' ? (
              <Spinner label={`Rendering status: ${activeRender.status}...`} />
            ) : pageImageUrl ? (
              <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-100 p-2 dark:border-slate-800 dark:bg-slate-900">
                <img
                  src={pageImageUrl}
                  alt={`Handwritten notes page ${pageNumber}`}
                  className="mx-auto max-h-[820px] w-auto rounded shadow-sm"
                />
              </div>
            ) : (
              <Spinner label="Loading page image..." />
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

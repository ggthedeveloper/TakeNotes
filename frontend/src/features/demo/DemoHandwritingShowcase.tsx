import { useState } from 'react';
import { BookOpen, Eye, PenTool, Sparkles } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { HandwrittenStudioPanel } from '@/features/handwriting/HandwrittenStudioPanel';
import { NotesViewer } from '@/features/notes/NotesViewer';
import {
  useAuthImageUrl,
  useHandwritingProfilesQuery,
  useReadyMadeFontsQuery,
} from '@/hooks/useHandwriting';
import { useNotesDocumentQuery } from '@/hooks/useNotes';

function ReadyMadeFontSampleCard({
  fontId,
  fontName,
  languages,
}: {
  fontId: string;
  fontName: string;
  languages: string[];
}) {
  const previewUrl = useAuthImageUrl(`/handwriting/fonts/${fontId}/preview`);
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold text-slate-900 dark:text-slate-100">{fontName}</span>
        <Badge variant="violet">Sample Style</Badge>
      </div>
      <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
        Supports: {languages.join(', ').toUpperCase()}
      </p>
      <div className="mt-2 flex h-24 items-center justify-center overflow-hidden rounded-lg border border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950">
        {previewUrl ? (
          <img
            src={previewUrl}
            alt={`${fontName} sample handwriting specimen`}
            className="max-h-full w-auto object-contain"
          />
        ) : (
          <span className="text-[11px] text-slate-400">Loading sample specimen...</span>
        )}
      </div>
    </div>
  );
}

export function DemoHandwritingShowcase({
  documentId,
  lectureTitle,
}: {
  documentId: string;
  lectureTitle: string;
}) {
  const notesQuery = useNotesDocumentQuery(documentId);
  const fontsQuery = useReadyMadeFontsQuery();
  const profilesQuery = useHandwritingProfilesQuery();
  const [compareTab, setCompareTab] = useState<'digital' | 'handwritten'>('handwritten');

  const readyFonts = fontsQuery.data ?? [];
  const personalProfiles = (profilesQuery.data?.items ?? []).filter(
    (p) => p.generation_status === 'completed' || p.current_version > 0,
  );

  return (
    <div className="space-y-5">
      <Alert variant="info" title="Sample Handwriting Styles • Never Fabricated Personal Identity">
        Ready-made notebook fonts shown below are bundled license-verified{' '}
        <strong>sample styles</strong>. Personalized handwriting profiles are only listed if you
        have trained and compiled your own samples in My Handwriting.
      </Alert>

      {/* Ready-Made Sample Styles Specimen Strip */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <Sparkles className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Ready-Made Sample Handwriting Styles ({readyFonts.length})
              </CardTitle>
              <CardDescription>
                Bundled local TTF fonts supporting ruled notebook pages, mathematical formulas, and
                diagrams offline.
              </CardDescription>
            </div>
            {personalProfiles.length > 0 ? (
              <Badge variant="emerald">
                Personal Compiled Profiles Available: {personalProfiles.length}
              </Badge>
            ) : (
              <Badge variant="neutral">Using Bundled Sample Styles</Badge>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {fontsQuery.isLoading ? (
            <Spinner label="Loading sample handwriting styles..." />
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {readyFonts.map((f) => (
                <ReadyMadeFontSampleCard
                  key={f.font_id}
                  fontId={f.font_id}
                  fontName={f.font_name}
                  languages={f.supported_languages}
                />
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Digital vs Handwritten View Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 dark:border-slate-800 dark:bg-slate-900">
          <button
            type="button"
            onClick={() => setCompareTab('handwritten')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              compareTab === 'handwritten'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-600 hover:text-slate-900 dark:text-slate-300'
            }`}
          >
            <PenTool className="h-3.5 w-3.5" aria-hidden="true" />
            Handwritten Notebook Renderer
          </button>
          <button
            type="button"
            onClick={() => setCompareTab('digital')}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold ${
              compareTab === 'digital'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-600 hover:text-slate-900 dark:text-slate-300'
            }`}
          >
            <Eye className="h-3.5 w-3.5" aria-hidden="true" />
            Professional Digital View
          </button>
        </div>
        <span className="text-xs text-slate-500 dark:text-slate-400">
          Active sample notes:{' '}
          <strong className="text-slate-700 dark:text-slate-200">{lectureTitle}</strong>
        </span>
      </div>

      {compareTab === 'handwritten' ? (
        <HandwrittenStudioPanel documentId={documentId} />
      ) : (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <CardTitle className="text-base">Professional Digital Notes View</CardTitle>
              </div>
              <Badge variant="indigo">Structured Digital Layout</Badge>
            </div>
            <CardDescription>
              Clean typographic reference of headings, math equations, worked examples, and diagrams
              for direct comparison with the handwritten notebook render.
            </CardDescription>
          </CardHeader>
          <CardContent className="max-h-[640px] overflow-y-auto">
            {notesQuery.isLoading ? (
              <Spinner label="Loading digital notes preview..." />
            ) : notesQuery.data?.document_content ? (
              <NotesViewer doc={notesQuery.data.document_content} />
            ) : (
              <Alert variant="warning">Select a valid demo notes document first.</Alert>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

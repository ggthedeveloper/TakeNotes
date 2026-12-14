import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  Download,
  Eye,
  PenTool,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Upload,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import {
  handwritingKeys,
  useAuthImageUrl,
  useCreateProfileMutation,
  useDeleteProfileMutation,
  useGenerateFontMutation,
  useHandwritingJobQuery,
  useHandwritingProfilesQuery,
  useProfileGlyphsQuery,
  useProfileVersionsQuery,
  useReadyMadeFontsQuery,
  useUpdateGlyphMutation,
  useUpdateProfileMutation,
  useUploadSamplesMutation,
} from '@/hooks/useHandwriting';
import { ApiClientError } from '@/services/apiClient';
import { fetchAuthenticatedBlob, handwritingService } from '@/services/handwritingService';
import type {
  HandwritingGlyph,
  HandwritingLanguage,
  ProfilePreviewResponse,
  ReadyMadeFont,
} from '@/types/api';

function ReadyMadeFontCard({ font }: { font: ReadyMadeFont }) {
  const previewUrl = useAuthImageUrl(font.preview_image);
  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="text-sm font-bold">{font.font_name}</CardTitle>
            <CardDescription className="text-xs">{font.attribution}</CardDescription>
          </div>
          <Badge variant="emerald">{font.license_name}</Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap gap-1.5">
          {font.supported_languages.map((lang) => (
            <Badge key={lang} variant="indigo">
              {lang}
            </Badge>
          ))}
          <Badge variant="neutral">{font.supported_glyphs} glyphs</Badge>
          {font.supports_devanagari && <Badge variant="violet">Devanagari</Badge>}
        </div>
        {previewUrl ? (
          <img
            src={previewUrl}
            alt={`${font.font_name} sample`}
            className="w-full rounded-lg border border-slate-200 bg-white dark:border-slate-800"
          />
        ) : (
          <div className="flex h-24 items-center justify-center rounded-lg bg-slate-50 text-xs text-slate-400 dark:bg-slate-900">
            Loading font preview...
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function GlyphReviewCard({
  glyph,
  onSaveMapping,
}: {
  glyph: HandwritingGlyph;
  onSaveMapping: (glyphId: string, character: string, verified: boolean) => Promise<void>;
}) {
  const imgUrl = useAuthImageUrl(`/handwriting/glyphs/${glyph.id}/image`);
  const [charInput, setCharInput] = useState(glyph.character);

  useEffect(() => {
    setCharInput(glyph.character);
  }, [glyph.character]);

  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-slate-200 bg-white p-2.5 dark:border-slate-800 dark:bg-slate-950">
      <div className="flex h-16 w-16 items-center justify-center rounded-lg border border-slate-100 bg-white">
        {imgUrl ? (
          <img src={imgUrl} alt={`Glyph ${glyph.character}`} className="h-14 w-14 object-contain" />
        ) : (
          <span className="text-[10px] text-slate-400">...</span>
        )}
      </div>
      <div className="flex w-full items-center gap-1">
        <input
          aria-label={`Character mapping for glyph ${glyph.id}`}
          type="text"
          maxLength={6}
          value={charInput}
          onChange={(e) => setCharInput(e.target.value)}
          className="w-full rounded border border-slate-300 px-1.5 py-0.5 text-center font-mono text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
        />
        <button
          type="button"
          onClick={() => void onSaveMapping(glyph.id, charInput, true)}
          aria-label={`Verify glyph ${glyph.character}`}
          className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${
            glyph.is_verified ? 'bg-emerald-100 text-emerald-800' : 'bg-indigo-600 text-white'
          }`}
        >
          {glyph.is_verified ? 'OK' : 'Save'}
        </button>
      </div>
      <span className="text-[10px] text-slate-500">
        v{glyph.variant_index} &bull; {Math.round(glyph.confidence * 100)}%
      </span>
    </div>
  );
}

export function MyHandwritingPage() {
  const queryClient = useQueryClient();
  const fontsQuery = useReadyMadeFontsQuery();
  const profilesQuery = useHandwritingProfilesQuery();
  const createProfile = useCreateProfileMutation();
  const deleteProfile = useDeleteProfileMutation();

  const [newName, setNewName] = useState('');
  const [newLang, setNewLang] = useState<HandwritingLanguage>('en');
  const [selectedProfileId, setSelectedProfileId] = useState<string>('');
  const [confirmDeleteProfileId, setConfirmDeleteProfileId] = useState<string | null>(null);
  const [deletingProfileId, setDeletingProfileId] = useState<string | null>(null);
  const [sampleFiles, setSampleFiles] = useState<File[]>([]);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [previewSampleText, setPreviewSampleText] = useState(
    'TakeNotes Handwriting Preview 0123456789\nE = mc^2, a^2 + b^2 = c^2\nHindi: विज्ञान और गणित के नोट्स',
  );
  const [previewResult, setPreviewResult] = useState<ProfilePreviewResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const profiles = useMemo(() => profilesQuery.data?.items ?? [], [profilesQuery.data]);
  useEffect(() => {
    if (!selectedProfileId && profiles.length > 0) {
      setSelectedProfileId(profiles[0].id);
    }
  }, [profiles, selectedProfileId]);

  const activeProfile = profiles.find((p) => p.id === selectedProfileId) ?? null;
  const glyphsQuery = useProfileGlyphsQuery(activeProfile?.id);
  const versionsQuery = useProfileVersionsQuery(activeProfile?.id);
  const uploadMutation = useUploadSamplesMutation(activeProfile?.id ?? '');
  const updateGlyphMutation = useUpdateGlyphMutation(activeProfile?.id ?? '');
  const generateFontMutation = useGenerateFontMutation(activeProfile?.id ?? '');
  const updateProfileMutation = useUpdateProfileMutation(activeProfile?.id ?? '');
  const jobQuery = useHandwritingJobQuery(activeJobId);

  useEffect(() => {
    if (jobQuery.data?.status === 'completed') {
      void profilesQuery.refetch();
      void versionsQuery.refetch();
    }
  }, [jobQuery.data, profilesQuery, versionsQuery]);

  const handleCreateProfile = async () => {
    setErrorMsg(null);
    setStatusMsg(null);
    if (!newName.trim()) {
      setErrorMsg('Please enter a profile name.');
      return;
    }
    try {
      const created = await createProfile.mutateAsync({
        profile_name: newName.trim(),
        language: newLang,
      });
      setSelectedProfileId(created.id);
      setNewName('');
      setStatusMsg(`Created profile "${created.profile_name}". Download the A4 template next.`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Failed to create profile.');
    }
  };

  const handleDownloadTemplate = async (lang: string) => {
    setErrorMsg(null);
    try {
      const blob = await fetchAuthenticatedBlob(`/handwriting/templates/${lang}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `handwriting_template_${lang}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setErrorMsg('Unable to download A4 sample template.');
    }
  };

  const handleUploadSamples = async () => {
    if (!activeProfile || sampleFiles.length === 0) return;
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await uploadMutation.mutateAsync(sampleFiles);
      setStatusMsg(
        `Extracted ${res.glyphs.length} glyph(s) (quality score ${Math.round(res.sample_quality_score * 100)}%). Review mappings below.`,
      );
      setSampleFiles([]);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Sample extraction failed.');
    }
  };

  const handleGenerateFont = async () => {
    if (!activeProfile) return;
    setErrorMsg(null);
    try {
      const res = await generateFontMutation.mutateAsync();
      setActiveJobId(res.job.id);
      setStatusMsg('Personal TTF compilation started.');
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Font generation failed.');
    }
  };

  const handleRunPreview = async () => {
    if (!activeProfile) return;
    setErrorMsg(null);
    try {
      const res = await handwritingService.previewProfile(activeProfile.id, previewSampleText);
      setPreviewResult(res);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Failed to generate preview.');
    }
  };

  const handleApproveProfile = async () => {
    if (!activeProfile) return;
    setErrorMsg(null);
    try {
      await updateProfileMutation.mutateAsync({ is_approved: true });
      setStatusMsg('Handwriting profile approved and ready for note rendering.');
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : 'Approval failed.');
    }
  };

  const glyphs = glyphsQuery.data ?? [];
  const versions = versionsQuery.data ?? [];

  return (
    <AppShell>
      <div className="space-y-8">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900 dark:text-slate-50">
            <PenTool className="h-6 w-6 text-indigo-600 dark:text-indigo-400" />
            My Handwriting &amp; Font Library
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Browse license-verified ready-made handwriting styles or create your own reusable TTF
            font from handwritten samples.
          </p>
        </div>

        {errorMsg && (
          <Alert variant="error" title="Error">
            {errorMsg}
          </Alert>
        )}
        {statusMsg && (
          <Alert variant="success" title="Update">
            {statusMsg}
          </Alert>
        )}

        {/* Section 1: Create Personal Profile & Profile List */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Create My Handwriting Profile</CardTitle>
              <CardDescription>Step 1: Choose a profile name and primary script.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div>
                <label
                  htmlFor="new-hw-name"
                  className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Profile Name
                </label>
                <input
                  id="new-hw-name"
                  type="text"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. Ada Lecture Notes"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                />
              </div>
              <div>
                <label
                  htmlFor="new-hw-lang"
                  className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
                >
                  Target Script / Language
                </label>
                <select
                  id="new-hw-lang"
                  value={newLang}
                  onChange={(e) => setNewLang(e.target.value as HandwritingLanguage)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                >
                  <option value="en">English + Math (en)</option>
                  <option value="hi">Hindi Devanagari (hi)</option>
                  <option value="hinglish">Hinglish Bilingual (hinglish)</option>
                </select>
              </div>
              <Button
                className="w-full"
                leftIcon={<Plus className="h-4 w-4" />}
                isLoading={createProfile.isPending}
                onClick={() => void handleCreateProfile()}
              >
                Create Profile
              </Button>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="text-base">Your Handwriting Profiles</CardTitle>
              <CardDescription>
                Select a profile to upload samples, review glyphs, compile TTF versions, or delete.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {profilesQuery.isLoading && <Spinner label="Loading profiles..." />}
              {!profilesQuery.isLoading && profiles.length === 0 && (
                <p className="text-sm text-slate-500 dark:text-slate-400">
                  Choose a ready-made handwriting style above or create your own personal
                  handwriting profile on the left.
                </p>
              )}
              <div className="space-y-3">
                {profiles.map((prof) => (
                  <div
                    key={prof.id}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3.5 transition ${
                      activeProfile?.id === prof.id
                        ? 'border-indigo-500 bg-indigo-50/40 dark:bg-indigo-950/30'
                        : 'border-slate-200 dark:border-slate-800'
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedProfileId(prof.id)}
                          className="text-sm font-bold text-slate-900 hover:underline dark:text-slate-100"
                        >
                          {prof.profile_name}
                        </button>
                        <Badge variant="indigo">{prof.language}</Badge>
                        <Badge
                          variant={prof.generation_status === 'completed' ? 'emerald' : 'neutral'}
                        >
                          {prof.generation_status}
                        </Badge>
                        {prof.is_approved && <Badge variant="emerald">Approved</Badge>}
                      </div>
                      <p className="text-xs text-slate-500">
                        TTF v{prof.current_version} &bull; Coverage{' '}
                        {Math.round((prof.glyph_coverage?.coverage_ratio ?? 0) * 100)}%
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => setSelectedProfileId(prof.id)}
                      >
                        Open Studio
                      </Button>
                      {confirmDeleteProfileId === prof.id ? (
                        <>
                          <Button
                            size="sm"
                            variant="danger"
                            isLoading={deletingProfileId === prof.id}
                            disabled={deletingProfileId !== null}
                            onClick={async () => {
                              setErrorMsg(null);
                              setDeletingProfileId(prof.id);
                              try {
                                await deleteProfile.mutateAsync(prof.id);
                                if (selectedProfileId === prof.id) {
                                  setSelectedProfileId('');
                                }
                              } catch (err) {
                                if (err instanceof ApiClientError && err.status === 404) {
                                  queryClient.invalidateQueries({
                                    queryKey: handwritingKeys.profiles,
                                  });
                                  if (selectedProfileId === prof.id) {
                                    setSelectedProfileId('');
                                  }
                                } else {
                                  setErrorMsg(
                                    err instanceof ApiClientError
                                      ? err.message
                                      : 'Unable to delete handwriting profile.',
                                  );
                                }
                              } finally {
                                setDeletingProfileId(null);
                                setConfirmDeleteProfileId(null);
                              }
                            }}
                          >
                            Confirm
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={deletingProfileId === prof.id}
                            onClick={() => setConfirmDeleteProfileId(null)}
                          >
                            Cancel
                          </Button>
                        </>
                      ) : (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={`Delete profile ${prof.profile_name}`}
                          disabled={deletingProfileId !== null}
                          onClick={() => setConfirmDeleteProfileId(prof.id)}
                        >
                          <Trash2 className="h-4 w-4 text-rose-500" />
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Section 2: Guided Workflow for Selected Personal Profile */}
        {activeProfile && (
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-lg">Studio: {activeProfile.profile_name}</CardTitle>
                  <CardDescription>
                    Follow Steps 2–8 to print your sample sheet, upload scans, review glyph
                    mappings, compile your `.ttf` font, and approve it.
                  </CardDescription>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  leftIcon={<Download className="h-3.5 w-3.5" />}
                  onClick={() => void handleDownloadTemplate(activeProfile.language)}
                >
                  Download A4 Sample Template ({activeProfile.language})
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-6">
              {/* Step 3: Sample Upload */}
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900/50">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Step 3: Upload Completed Sample Sheet(s) (PNG, JPEG, or Multi-Page PDF)
                </h3>
                <div className="flex flex-wrap items-center gap-3">
                  <input
                    aria-label="Upload handwriting sample files"
                    type="file"
                    accept=".png,.jpg,.jpeg,.pdf"
                    multiple
                    onChange={(e) => setSampleFiles(Array.from(e.target.files ?? []))}
                    className="text-xs text-slate-600 dark:text-slate-300"
                  />
                  <Button
                    size="sm"
                    leftIcon={<Upload className="h-3.5 w-3.5" />}
                    disabled={sampleFiles.length === 0}
                    isLoading={uploadMutation.isPending}
                    onClick={() => void handleUploadSamples()}
                  >
                    Extract &amp; Segment Characters
                  </Button>
                </div>
                {(activeProfile.glyph_coverage?.warnings ?? []).length > 0 && (
                  <ul className="list-disc pl-5 text-xs text-amber-700 dark:text-amber-300">
                    {(activeProfile.glyph_coverage.warnings ?? []).map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Steps 4 & 5: Extracted Glyphs Review */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Steps 4–5: Review &amp; Correct Extracted Glyphs ({glyphs.length})
                  </h3>
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                      disabled={glyphs.length === 0}
                      isLoading={generateFontMutation.isPending}
                      onClick={() => void handleGenerateFont()}
                    >
                      Compile Personal TTF Font
                    </Button>
                    {jobQuery.data && (
                      <Badge variant={jobQuery.data.status === 'completed' ? 'emerald' : 'indigo'}>
                        {jobQuery.data.status} ({jobQuery.data.progress}%)
                      </Badge>
                    )}
                  </div>
                </div>

                {glyphs.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No glyphs extracted yet. Upload a filled sample sheet above.
                  </p>
                ) : (
                  <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-6 lg:grid-cols-10">
                    {glyphs.slice(0, 60).map((g) => (
                      <GlyphReviewCard
                        key={g.id}
                        glyph={g}
                        onSaveMapping={async (glyphId, ch, verified) => {
                          await updateGlyphMutation.mutateAsync({
                            glyphId,
                            character: ch,
                            is_verified: verified,
                          });
                        }}
                      />
                    ))}
                  </div>
                )}
              </div>

              {/* Steps 7 & 8: Live Personal Font Preview & Approval */}
              {activeProfile.current_version > 0 && (
                <div className="space-y-4 rounded-xl border border-indigo-200 bg-indigo-50/30 p-4 dark:border-indigo-900/60 dark:bg-indigo-950/20">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      Steps 7–8: Live Personalized Font Preview &amp; Approval (v
                      {activeProfile.current_version})
                    </h3>
                    <div className="flex items-center gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        leftIcon={<Eye className="h-3.5 w-3.5" />}
                        onClick={() => void handleRunPreview()}
                      >
                        Render Sample Text
                      </Button>
                      <Button
                        size="sm"
                        leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                        isLoading={updateProfileMutation.isPending}
                        onClick={() => void handleApproveProfile()}
                      >
                        {activeProfile.is_approved ? 'Approved' : 'Approve & Save Font'}
                      </Button>
                    </div>
                  </div>

                  <textarea
                    aria-label="Preview sample text"
                    rows={3}
                    value={previewSampleText}
                    onChange={(e) => setPreviewSampleText(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white p-2.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />

                  {previewResult && (
                    <div className="space-y-3">
                      {previewResult.warnings.length > 0 && (
                        <Alert variant="warning" title="Missing Glyph Notice">
                          {previewResult.warnings.join(' ')}
                        </Alert>
                      )}
                      <img
                        src={`data:image/png;base64,${previewResult.preview_base64}`}
                        alt="Generated personal handwriting preview"
                        className="w-full rounded-lg border border-slate-200 bg-white shadow-sm"
                      />
                    </div>
                  )}

                  {versions.length > 0 && (
                    <div className="text-xs text-slate-500">
                      Versions compiled: {versions.map((v) => `v${v.version_number}`).join(', ')}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        )}

        {/* Section 3: Ready-Made Handwriting Library */}
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900 dark:text-slate-100">
                <ShieldCheck className="h-5 w-5 text-emerald-600" />
                Ready-Made Handwriting Library (License-Verified)
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                SIL Open Font License 1.1 &amp; Apache 2.0 fonts with live HarfBuzz shaping and
                Devanagari support.
              </p>
            </div>
          </div>

          {fontsQuery.isLoading ? (
            <Spinner label="Loading font library..." />
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {(fontsQuery.data ?? []).map((font) => (
                <ReadyMadeFontCard key={font.font_id} font={font} />
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}

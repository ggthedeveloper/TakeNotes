import { useState, type FormEvent } from 'react';
import { FileUp, Mic, X } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { useUploadAudioMutation, useUploadSubtitleMutation } from '@/hooks/useIngestion';
import { ApiClientError } from '@/services/apiClient';
import type { Lecture } from '@/types/api';

export function LectureUploadModal({
  mode,
  lecture,
  sourceId,
  onClose,
}: {
  mode: 'subtitle' | 'audio' | null;
  lecture: Lecture | null;
  sourceId: string;
  onClose: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState('en');
  const [authorized, setAuthorized] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const subtitleMutation = useUploadSubtitleMutation(sourceId);
  const audioMutation = useUploadAudioMutation(sourceId);

  if (!mode || !lecture) return null;

  const activeMutation = mode === 'subtitle' ? subtitleMutation : audioMutation;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!file) {
      setLocalError('Please choose a file to upload.');
      return;
    }
    if (mode === 'audio' && !authorized) {
      setLocalError('You must confirm you are authorized to upload and transcribe this audio.');
      return;
    }

    try {
      if (mode === 'subtitle') {
        await subtitleMutation.mutateAsync({
          lectureId: lecture.id,
          file,
          language,
        });
      } else {
        await audioMutation.mutateAsync({
          lectureId: lecture.id,
          file,
          userAuthorized: authorized,
          language: language === 'auto' ? undefined : language,
        });
      }
      setFile(null);
      setAuthorized(false);
      onClose();
    } catch {
      // Handled via mutation error
    }
  };

  const serverError =
    activeMutation.error instanceof ApiClientError
      ? activeMutation.error.message
      : activeMutation.error
        ? 'Upload failed. Please check the file and try again.'
        : null;

  const errorMessage = localError || serverError;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="upload-modal-title"
    >
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white shadow-lg dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <div className="flex items-center gap-2">
            {mode === 'subtitle' ? (
              <FileUp className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            ) : (
              <Mic className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            )}
            <h2
              id="upload-modal-title"
              className="text-base font-semibold text-slate-900 dark:text-slate-100"
            >
              {mode === 'subtitle' ? 'Upload SRT / VTT Subtitles' : 'Upload Authorized Audio'}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 px-6 py-5" noValidate>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Target lecture:{' '}
            <span className="font-medium text-slate-800 dark:text-slate-200">{lecture.title}</span>
          </p>

          {errorMessage && <Alert variant="error">{errorMessage}</Alert>}

          <div className="space-y-1.5">
            <label
              htmlFor="upload-file-input"
              className="block text-sm font-medium text-slate-700 dark:text-slate-200"
            >
              {mode === 'subtitle'
                ? 'Subtitle File (.srt or .vtt)'
                : 'Audio File (.mp3, .wav, .m4a, .ogg, .webm, .flac)'}
            </label>
            <input
              id="upload-file-input"
              type="file"
              accept={
                mode === 'subtitle'
                  ? '.srt,.vtt,text/vtt'
                  : '.mp3,.wav,.m4a,.mp4,.ogg,.webm,.flac,audio/*'
              }
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-indigo-50 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-indigo-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:file:bg-indigo-950/60 dark:file:text-indigo-300"
            />
          </div>

          <Input
            label="Language Code"
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            placeholder={mode === 'subtitle' ? 'en' : 'en or auto'}
            helperText={
              mode === 'audio'
                ? "Enter ISO code (e.g. 'en') or 'auto' for automatic language detection."
                : "Language code stored with this subtitle track (e.g. 'en')."
            }
          />

          {mode === 'audio' && (
            <label className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800/50 dark:text-slate-300">
              <input
                type="checkbox"
                checked={authorized}
                onChange={(e) => setAuthorized(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <span>
                I confirm that I own or am explicitly authorized to upload and transcribe this audio
                recording.
              </span>
            </label>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" isLoading={activeMutation.isPending}>
              {mode === 'subtitle' ? 'Upload & Parse Subtitles' : 'Upload & Start Transcription'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

import type { YouTubeDetectedType } from '@/types/api';

const ALLOWED_HOSTS = new Set([
  'youtube.com',
  'www.youtube.com',
  'm.youtube.com',
  'music.youtube.com',
  'youtu.be',
  'www.youtu.be',
]);

const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
const PLAYLIST_ID_RE = /^[A-Za-z0-9_-]{10,64}$/;

export interface ClientYouTubeDetection {
  valid: boolean;
  detectedType?: YouTubeDetectedType;
  videoId?: string;
  playlistId?: string;
  error?: string;
}

export function detectYouTubeUrl(rawUrl: string): ClientYouTubeDetection {
  const trimmed = rawUrl.trim();
  if (!trimmed) {
    return { valid: false, error: 'Please enter a YouTube video or playlist URL.' };
  }
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return { valid: false, error: 'Enter a valid URL starting with https://' };
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return { valid: false, error: 'Only HTTP/HTTPS YouTube URLs are supported.' };
  }

  const host = parsed.hostname.toLowerCase();
  if (!ALLOWED_HOSTS.has(host)) {
    return { valid: false, error: 'URL must belong to youtube.com or youtu.be.' };
  }

  const pathParts = parsed.pathname.split('/').filter(Boolean);
  const rawList = parsed.searchParams.get('list');
  const playlistId = rawList && PLAYLIST_ID_RE.test(rawList) ? rawList : undefined;

  let videoId: string | undefined;
  if (host === 'youtu.be' || host === 'www.youtu.be') {
    if (pathParts.length === 1 && VIDEO_ID_RE.test(pathParts[0])) {
      videoId = pathParts[0];
    }
  } else if (parsed.pathname === '/watch' || parsed.pathname === '/watch/') {
    const v = parsed.searchParams.get('v');
    if (v && VIDEO_ID_RE.test(v)) {
      videoId = v;
    }
  } else if (
    pathParts.length >= 2 &&
    ['shorts', 'live', 'embed'].includes(pathParts[0]) &&
    VIDEO_ID_RE.test(pathParts[1])
  ) {
    videoId = pathParts[1];
  }

  if (videoId && playlistId) {
    return { valid: true, detectedType: 'video_and_playlist', videoId, playlistId };
  }
  if (playlistId && (parsed.pathname.startsWith('/playlist') || !videoId)) {
    return { valid: true, detectedType: 'playlist', playlistId };
  }
  if (videoId) {
    return { valid: true, detectedType: 'video', videoId };
  }

  return {
    valid: false,
    error: 'Could not detect a valid YouTube video or playlist ID.',
  };
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds < 0) {
    return '—';
  }
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
  return `${mins}:${String(secs).padStart(2, '0')}`;
}

export function formatTimestamp(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${String(hrs).padStart(2, '0')}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

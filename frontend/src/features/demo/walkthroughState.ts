export type WalkthroughStatus = 'not_started' | 'in_progress' | 'skipped' | 'completed';

export interface WalkthroughState {
  step: number;
  status: WalkthroughStatus;
  selectedLectureIndex: number;
}

export interface WalkthroughStepDef {
  step: number;
  id: string;
  shortTitle: string;
  title: string;
  subtitle: string;
}

export const WALKTHROUGH_STEPS: WalkthroughStepDef[] = [
  {
    step: 1,
    id: 'introduction',
    shortTitle: 'Introduction',
    title: 'Explore TakeNotes',
    subtitle:
      'See how a lecture becomes structured study notes, personalized handwritten pages and exportable documents.',
  },
  {
    step: 2,
    id: 'select-lecture',
    shortTitle: 'Sample Lecture',
    title: 'Select a Sample Lecture',
    subtitle:
      'Switch between both offline Linear Algebra lectures and preview the offline sample lecture player.',
  },
  {
    step: 3,
    id: 'transcript',
    shortTitle: 'Transcript',
    title: 'Explore the Timestamped Transcript',
    subtitle:
      'Search spoken segments, scrub timestamps, and inspect sample equations and explanations linked to each segment.',
  },
  {
    step: 4,
    id: 'understanding',
    shortTitle: 'Understanding',
    title: 'View Lecture Understanding & Topic Extraction',
    subtitle:
      'Explore extracted teaching order, concept links, worked examples, equations, and cross-lecture synthesis.',
  },
  {
    step: 5,
    id: 'notes-comparison',
    shortTitle: 'Notes & Compare',
    title: 'Explore Study Notes & Compare with Transcript',
    subtitle:
      'Compare raw timestamped lecture segments alongside structured headings, equations, worked examples, and diagrams.',
  },
  {
    step: 6,
    id: 'handwriting',
    shortTitle: 'Handwriting',
    title: 'Compare Professional & Handwritten Views',
    subtitle:
      'Compare clean digital formatting against ruled, grid, dotted, or plain handwritten notebook pages.',
  },
  {
    step: 7,
    id: 'document-studio',
    shortTitle: 'Document Studio',
    title: 'Open Document Studio',
    subtitle:
      'Inspect all 7 supported output formats powered directly by TakeNotes local rendering engines.',
  },
  {
    step: 8,
    id: 'exports',
    shortTitle: 'Export Formats',
    title: 'Preview & Download All 7 Export Formats',
    subtitle:
      'Generate real previews and downloadable files across PDF, Handwritten PDF, PNG, HTML, Markdown, TXT, and SVG.',
  },
  {
    step: 9,
    id: 'complete',
    shortTitle: 'Finish',
    title: 'Finish & Explore Independently',
    subtitle:
      'You completed the offline walkthrough. Explore any demo tab freely or start a real project whenever ready.',
  },
];

const STORAGE_PREFIX = 'lecturenote.demo_walkthrough.v1';

export function buildDefaultWalkthroughState(): WalkthroughState {
  return {
    step: 1,
    status: 'not_started',
    selectedLectureIndex: 0,
  };
}

export function loadWalkthroughState(scopeKey: string): WalkthroughState {
  try {
    const raw = window.localStorage.getItem(`${STORAGE_PREFIX}:${scopeKey}`);
    if (!raw) return buildDefaultWalkthroughState();
    const parsed = JSON.parse(raw) as Partial<WalkthroughState>;
    const step =
      typeof parsed.step === 'number' && parsed.step >= 1 && parsed.step <= WALKTHROUGH_STEPS.length
        ? Math.floor(parsed.step)
        : 1;
    const status: WalkthroughStatus =
      parsed.status === 'in_progress' ||
      parsed.status === 'skipped' ||
      parsed.status === 'completed' ||
      parsed.status === 'not_started'
        ? parsed.status
        : 'not_started';
    const selectedLectureIndex =
      typeof parsed.selectedLectureIndex === 'number' && parsed.selectedLectureIndex >= 0
        ? Math.floor(parsed.selectedLectureIndex)
        : 0;
    return { step, status, selectedLectureIndex };
  } catch {
    return buildDefaultWalkthroughState();
  }
}

export function saveWalkthroughState(scopeKey: string, state: WalkthroughState): void {
  try {
    window.localStorage.setItem(`${STORAGE_PREFIX}:${scopeKey}`, JSON.stringify(state));
  } catch {
    // Ignore storage quota or private browsing errors gracefully.
  }
}

export function resetWalkthroughState(scopeKey: string): WalkthroughState {
  const initial: WalkthroughState = {
    step: 1,
    status: 'in_progress',
    selectedLectureIndex: 0,
  };
  saveWalkthroughState(scopeKey, initial);
  return initial;
}

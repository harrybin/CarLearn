export interface Cue {
    visualId: string;
    startMs: number;
    endMs: number;
}

export interface Segment {
    id: string;
    text: string;
    startMs: number;
    endMs: number;
}

export interface PreviewChapter {
    id: string;
    title: string;
    durationMs: number;
    segments: Segment[];
    keyTakeaways: string[];
}

export interface PreviewCourse {
    jobId: string;
    title: string;
    examCode: string;
    language: string;
    cover: string | null;
    chapters: PreviewChapter[];
}

export interface PreviewVisual {
    image: string;
    title: string;
    caption: string;
}

export interface ChapterMedia {
    id: string;
    audio: string;
    cues: Cue[];
    visuals: Record<string, PreviewVisual>;
}

export const SPEEDS = [0.75, 1, 1.25, 1.5, 1.75, 2];
export const SKIP_MS = 15_000;

/** Same rule as the phone's CueEngine: half-open ranges, on overlap the cue that starts last wins. */
export function activeCue(cues: Cue[], ms: number): Cue | null {
    let found: Cue | null = null;
    for (const cue of cues) {
        if (cue.startMs <= ms && ms < cue.endMs) {
            if (!found || cue.startMs >= found.startMs) found = cue;
        }
    }
    return found;
}

export function activeSegment(segments: Segment[], ms: number): string | null {
    return (
        segments.find((segment) => segment.startMs <= ms && ms < segment.endMs)
            ?.id ?? null
    );
}

export function clampSeek(ms: number, durationMs: number): number {
    return Math.min(Math.max(0, ms), Math.max(0, durationMs));
}

export function formatClock(ms: number): string {
    const total = Math.max(0, Math.floor(ms / 1000));
    const minutes = Math.floor(total / 60);
    const seconds = total % 60;
    return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

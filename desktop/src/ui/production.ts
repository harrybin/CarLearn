import type { Job } from "./bridge";

export type ProductionState = "running" | "interrupted" | "failed" | "done";

export const STALL_MS = 60_000;
export const productionStages = ["crawl", "structure", "media", "completed"];

export function productionState(job: Job): ProductionState {
    switch (job.status) {
        case "running":
        case "cancelling":
            return "running";
        case "completed":
            return "done";
        case "failed":
            return "failed";
        default:
            return "interrupted";
    }
}

export const stateLabels: Record<ProductionState, string> = {
    running: "Läuft",
    interrupted: "Unterbrochen",
    failed: "Fehlgeschlagen",
    done: "Fertig",
};

function elapsedSince(iso: string | undefined, now: number): number {
    const start = iso ? Date.parse(iso) : Number.NaN;
    return Number.isFinite(start) ? Math.max(0, now - start) : 0;
}

export function formatElapsed(ms: number): string {
    const seconds = Math.floor(ms / 1000);
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const rest = String(seconds % 60).padStart(2, "0");
    return hours > 0
        ? `${hours}:${String(minutes).padStart(2, "0")}:${rest}`
        : `${minutes}:${rest}`;
}

export function runningFor(job: Job, now: number): number {
    return elapsedSince(job.startedAt, now);
}

export function isStalled(job: Job, now: number): boolean {
    return (
        productionState(job) === "running" &&
        elapsedSince(job.updatedAt, now) > STALL_MS
    );
}

/**
 * Chapter counter for the card. While a chapter is still being worked on the
 * counter names that chapter ("Kapitel 1 von 8"), not the finished count.
 */
export function chapterCounter(job: Job): string | undefined {
    if (job.total <= 0) return undefined;
    const working =
        productionState(job) === "running" &&
        (job.stage === "structure" || job.stage === "media") &&
        job.completed < job.total;
    if (working) return `Kapitel ${job.completed + 1} von ${job.total}`;
    return `${job.completed} von ${job.total} Kapiteln fertig`;
}

export function stageStatus(
    job: Job | undefined,
    stage: string,
): "done" | "current" | "pending" {
    if (!job) return "pending";
    if (job.status === "completed") return "done";
    const current = productionStages.indexOf(job.stage);
    const index = productionStages.indexOf(stage);
    if (current < 0) return "pending";
    if (index < current) return "done";
    return index === current ? "current" : "pending";
}

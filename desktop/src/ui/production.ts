import type { Job } from "./bridge";
import { t, type MessageKey } from "./i18n";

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

const stateKeys: Record<ProductionState, MessageKey> = {
    running: "state.running",
    interrupted: "state.interrupted",
    failed: "state.failed",
    done: "state.done",
};

export function stateLabel(state: ProductionState): string {
    return t(stateKeys[state]);
}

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

export function chapterCounter(job: Job): string | undefined {
    if (job.total <= 0) return undefined;
    const chapter = job.progressParams?.chapter;
    if (chapter === 0)
        return t("counter.done", {
            completed: job.progressParams?.mediaCompleted ?? job.completed,
            total: job.total,
        });
    if (
        job.status !== "completed" &&
        chapter !== undefined &&
        chapter > 0 &&
        chapter <= job.total
    )
        return t("counter.working", { current: chapter, total: job.total });
    const working =
        productionState(job) === "running" &&
        (job.stage === "structure" || job.stage === "media") &&
        job.completed < job.total;
    if (working)
        return t("counter.working", {
            current: job.completed + 1,
            total: job.total,
        });
    return t("counter.done", { completed: job.completed, total: job.total });
}

export function stageStatus(
    job: Job | undefined,
    stage: string,
): "done" | "current" | "pending" {
    if (!job) return "pending";
    if (job.status === "completed") return "done";
    const count =
        stage === "structure"
            ? job.progressParams?.draftsCompleted
            : stage === "media"
              ? job.progressParams?.mediaCompleted
              : undefined;
    if (count !== undefined && job.total > 0) {
        if (count >= job.total) return "done";
        if (
            count > 0 ||
            job.stage === stage ||
            (stage === "structure" && job.stage === "media")
        )
            return "current";
        return "pending";
    }
    const current = productionStages.indexOf(job.stage);
    const index = productionStages.indexOf(stage);
    if (current < 0) return "pending";
    if (index < current) return "done";
    return index === current ? "current" : "pending";
}

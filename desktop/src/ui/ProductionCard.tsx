import type { Job } from "./bridge";
import {
    chapterCounter,
    formatElapsed,
    isStalled,
    productionStages,
    productionState,
    runningFor,
    stageStatus,
    stateLabels,
} from "./production";

export const stageNames: Record<string, string> = {
    start: "Vorbereitung",
    crawl: "Quellen lesen",
    structure: "Kapitel schreiben",
    media: "Audio & Visuals",
    completed: "Paket bereit",
};

type Props = {
    job: Job | undefined;
    now: number;
    busy: boolean;
    onCancel: (id: string) => void;
    onResume: (id: string) => void;
    onDiscard: (id: string) => void;
};

export function ProductionCard({
    job,
    now,
    busy,
    onCancel,
    onResume,
    onDiscard,
}: Props) {
    const state = job ? productionState(job) : undefined;
    const running = state === "running";
    const stalled = job ? isStalled(job, now) : false;
    const counter = job ? chapterCounter(job) : undefined;
    return (
        <section
            className={`card progress-card${state ? ` state-${state}` : ""}`}
            aria-busy={running}
        >
            <div className="production-head">
                <p className="eyebrow">02 / PRODUKTION</p>
                {state ? (
                    <span className={`state-badge ${state}`} role="status">
                        {running ? (
                            <span className="spinner" aria-hidden="true" />
                        ) : null}
                        {stateLabels[state]}
                    </span>
                ) : null}
            </div>
            {job?.courseTitle ? (
                <p className="course-title" title={job.courseTitle}>
                    {job.courseTitle}
                </p>
            ) : null}
            <h2>
                {job
                    ? (stageNames[job.stage] ?? job.stage)
                    : "Bereit, wenn du es bist."}
            </h2>
            <div className="progress-number">
                {job ? `${job.progress}%` : "—"}
                <span>
                    {running && job
                        ? `läuft seit ${formatElapsed(runningFor(job, now))}`
                        : state === "done"
                          ? "abgeschlossen"
                          : "Fortschritt"}
                </span>
            </div>
            <div className={running ? "bar running" : "bar"}>
                <progress
                    max={100}
                    value={job?.progress ?? 0}
                    aria-label="Gesamtfortschritt"
                />
            </div>
            {job && (state === "interrupted" || state === "failed") ? (
                <div className="resume-actions">
                    <button
                        className="primary"
                        disabled={busy}
                        onClick={() => onResume(job.id)}
                    >
                        Produktion fortsetzen ↻
                    </button>
                    <button
                        className="secondary"
                        disabled={busy}
                        onClick={() => onDiscard(job.id)}
                    >
                        Verwerfen / neu starten
                    </button>
                    <p className="hint">
                        Fertige Kapiteltexte und Audiodateien werden
                        wiederverwendet.
                    </p>
                </div>
            ) : null}
            <ol className="stages">
                {productionStages.map((stage, index) => {
                    const status = stageStatus(job, stage);
                    return (
                        <li
                            key={stage}
                            className={`${status}${status === "current" && running ? " active" : ""}`}
                        >
                            <span>
                                {status === "done"
                                    ? "✓"
                                    : String(index + 1).padStart(2, "0")}
                            </span>
                            {stageNames[stage]}
                        </li>
                    );
                })}
            </ol>
            {job ? (
                <div className="job-detail" aria-live="polite">
                    {job.currentTitle ? (
                        <p className="current-title" title={job.currentTitle}>
                            <span>{counter ?? "Aktuell"}</span>
                            {job.currentTitle}
                        </p>
                    ) : counter ? (
                        <p className="hint">{counter}</p>
                    ) : null}
                    <p className="last-message">{job.message}</p>
                    {stalled ? (
                        <p className="stall-hint">
                            Arbeitet noch … seit über einer Minute keine neue
                            Meldung. Lange Kapitel brauchen beim Vertonen etwas
                            Zeit.
                        </p>
                    ) : null}
                    {running ? (
                        <button
                            className="secondary"
                            disabled={busy || job.status === "cancelling"}
                            onClick={() => onCancel(job.id)}
                        >
                            {job.status === "cancelling"
                                ? "Wird angehalten …"
                                : "Anhalten"}
                        </button>
                    ) : null}
                </div>
            ) : (
                <p className="hint">
                    Während der Erstellung kannst du hier jede Phase verfolgen.
                </p>
            )}
        </section>
    );
}

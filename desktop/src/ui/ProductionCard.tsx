import { courseLabel, deliveryText, type Job } from "./bridge";
import {
    chapterCounter,
    formatElapsed,
    isStalled,
    productionStages,
    productionState,
    runningFor,
    stageStatus,
    stateLabel,
} from "./production";
import { t, type MessageKey } from "./i18n";

const stageKeys: Record<string, MessageKey> = {
    start: "stage.start",
    crawl: "stage.crawl",
    structure: "stage.structure",
    media: "stage.media",
    completed: "stage.completed",
};

const phaseKeys: Record<string, MessageKey> = {
    crawl: "stage.crawl",
    draft: "stage.structure",
    synthesis: "phase.synthesis",
    encode: "phase.encode",
    visuals: "phase.visuals",
    packaging: "phase.packaging",
    chapter: "phase.chapter",
};

function PhaseDetail({ job, running }: { job: Job; running: boolean }) {
    const params = job.progressParams;
    const key = params?.phase ? phaseKeys[params.phase] : undefined;
    if (!params || !key || job.status === "completed") return null;
    const counter =
        params.phaseCompleted !== undefined && params.phaseTotal !== undefined
            ? t(
                  params.phase === "synthesis"
                      ? "phase.segments"
                      : params.phase === "visuals"
                        ? "phase.visualCount"
                        : "phase.counter",
                  {
                      completed: params.phaseCompleted,
                      total: params.phaseTotal,
                  },
              )
            : "";
    return (
        <div className="phase-detail">
            <p>
                {t(key)}
                {counter ? `: ${counter}` : ""}
            </p>
            {params.elapsedMs !== undefined ? (
                <p className="hint">
                    {t("phase.elapsed", {
                        elapsed: formatElapsed(params.elapsedMs),
                    })}
                </p>
            ) : null}
            {running &&
            params.etaSeconds !== undefined &&
            params.etaSeconds >= 0 ? (
                <p className="hint">
                    {t("phase.eta", {
                        remaining: formatElapsed(params.etaSeconds * 1000),
                    })}
                </p>
            ) : null}
        </div>
    );
}

export function stageName(stage: string): string {
    const key = stageKeys[stage];
    return key ? t(key) : stage;
}

type Props = {
    job: Job | undefined;
    now: number;
    busy: boolean;
    onCancel: (id: string) => void;
    onResume: (id: string) => void;
    onDiscard: (id: string) => void;
    onSend?: (id: string) => void;
    onDelete?: (job: Job) => void;
    phonePaired?: boolean;
};

export function ProductionCard({
    job,
    now,
    busy,
    onCancel,
    onResume,
    onDiscard,
    onSend,
    onDelete,
    phonePaired = false,
}: Props) {
    const state = job ? productionState(job) : undefined;
    const running = state === "running";
    const stalled = job ? isStalled(job, now) : false;
    const counter = job ? chapterCounter(job) : undefined;
    const courseName = job?.courseTitle || (state === "done" ? job?.title : "");
    const label = courseName ? courseLabel(job?.examCode, courseName) : "";
    const delivery = job ? deliveryText(job.delivery, phonePaired) : "";
    const sending =
        job?.delivery?.state === "transferring" ||
        job?.delivery?.state === "sent";
    return (
        <section
            className={`card progress-card${state ? ` state-${state}` : ""}`}
            aria-busy={running}
        >
            <div className="production-head">
                <p className="eyebrow">{t("card.eyebrow")}</p>
                {state ? (
                    <span className={`state-badge ${state}`} role="status">
                        {running ? (
                            <span className="spinner" aria-hidden="true" />
                        ) : null}
                        {stateLabel(state)}
                    </span>
                ) : null}
            </div>
            {label ? (
                <p className="course-title" title={label}>
                    {label}
                </p>
            ) : null}
            {job?.instructions ? (
                <p className="card-notes" title={job.instructions}>
                    {t("card.notes", { notes: job.instructions })}
                </p>
            ) : null}
            <h2>{job ? stageName(job.stage) : t("card.idle")}</h2>
            <div className="progress-number">
                {job ? `${job.progress}%` : "—"}
                <span>
                    {running && job
                        ? t("card.runningFor", {
                              elapsed: formatElapsed(runningFor(job, now)),
                          })
                        : state === "done"
                          ? t("card.finished")
                          : t("card.progress")}
                </span>
            </div>
            <div className={running ? "bar running" : "bar"}>
                <progress
                    max={100}
                    value={job?.progress ?? 0}
                    aria-label={t("card.progressLabel")}
                />
            </div>
            {job && (state === "interrupted" || state === "failed") ? (
                <div className="resume-actions">
                    <button
                        className="primary"
                        disabled={busy}
                        onClick={() => onResume(job.id)}
                    >
                        {t("card.resume")}
                    </button>
                    <button
                        className="secondary"
                        disabled={busy}
                        onClick={() => onDiscard(job.id)}
                    >
                        {t("card.discard")}
                    </button>
                    {onDelete ? (
                        <button
                            className="danger"
                            disabled={busy}
                            onClick={() => onDelete(job)}
                        >
                            {t("common.delete")}
                        </button>
                    ) : null}
                    <p className="hint">{t("card.reuseHint")}</p>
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
                            {stageName(stage)}
                        </li>
                    );
                })}
            </ol>
            {job ? (
                <div className="job-detail" aria-live="polite">
                    <PhaseDetail job={job} running={running} />
                    {job.currentTitle ? (
                        <p className="current-title" title={job.currentTitle}>
                            <span>{counter ?? t("card.current")}</span>
                            {job.currentTitle}
                        </p>
                    ) : counter ? (
                        <p className="hint">{counter}</p>
                    ) : null}
                    <p className="last-message">{job.message}</p>
                    {stalled ? (
                        <p className="stall-hint">{t("card.stalled")}</p>
                    ) : null}
                    {state === "done" && onSend ? (
                        <div className="send-row">
                            <button
                                className="primary"
                                disabled={busy || sending}
                                onClick={() => onSend(job.id)}
                            >
                                {job.delivery?.state === "received"
                                    ? t("send.again")
                                    : t("send.button")}{" "}
                                <span>→</span>
                            </button>
                            {delivery ? (
                                <p className="delivery" role="status">
                                    {delivery}
                                </p>
                            ) : null}
                        </div>
                    ) : null}
                    {running ? (
                        <button
                            className="secondary"
                            disabled={busy || job.status === "cancelling"}
                            onClick={() => onCancel(job.id)}
                        >
                            {job.status === "cancelling"
                                ? t("card.cancelling")
                                : t("card.cancel")}
                        </button>
                    ) : null}
                    {running && onDelete ? (
                        <button
                            className="danger"
                            disabled={busy}
                            onClick={() => onDelete(job)}
                        >
                            {t("common.delete")}
                        </button>
                    ) : null}
                </div>
            ) : (
                <p className="hint">{t("card.empty")}</p>
            )}
        </section>
    );
}

import { useEffect, useState } from "react";
import {
    courseLabel,
    defaultVoice,
    deliveryText,
    bridgeReady,
    desktopApi,
    EXAM_CODE,
    isActive,
    voiceLabel,
    VOICES,
    type Voice,
    MAX_INSTRUCTIONS,
    shortUrl,
    urlOk,
    changedUrl,
    type HostCandidate,
    type Job,
    type Snapshot,
} from "./bridge";
import logo from "./assets/learnontheroad.svg";
import { ProductionCard } from "./ProductionCard";
import { Player } from "./Player";
import { UpdateCard } from "./UpdateCard";
import {
    language as uiLanguage,
    locale,
    setLanguage as setUiLanguage,
    t,
    type LanguageSetting,
    type MessageKey,
} from "./i18n";

type Tab = "studio" | "library" | "pairing" | "settings";
const tabs: { id: Tab; label: MessageKey; icon: string }[] = [
    { id: "studio", label: "tab.studio", icon: "+" },
    { id: "library", label: "tab.library", icon: "▤" },
    { id: "pairing", label: "tab.pairing", icon: "⇄" },
    { id: "settings", label: "tab.settings", icon: "⚙" },
];
const empty: Snapshot = {
    jobs: [],
    logs: [],
    libraryPath: "",
    pairing: { active: false },
};

export function App() {
    const [tab, setTab] = useState<Tab>("studio");
    const [snapshot, setSnapshot] = useState(empty);
    const [ready, setReady] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const [busy, setBusy] = useState(false);
    const [url, setUrl] = useState("");
    const [language, setLanguage] = useState("de");
    const [voice, setVoice] = useState<Voice>(defaultVoice("de"));
    const [host, setHost] = useState("");
    const [hosts, setHosts] = useState<HostCandidate[] | null>(null);
    const [selectedHost, setSelectedHost] = useState("");
    const [token, setToken] = useState("");
    const [auth, setAuth] = useState<string | null>(null);
    const [now, setNow] = useState(() => Date.now());
    const [title, setTitle] = useState("");
    const [examCode, setExamCode] = useState("");
    const [instructions, setInstructions] = useState("");
    const [chapterParallelism, setChapterParallelism] = useState(2);
    const [identityFor, setIdentityFor] = useState("");
    const [detecting, setDetecting] = useState(false);
    const [previewing, setPreviewing] = useState("");
    const [deleting, setDeleting] = useState<Job | null>(null);
    const [renaming, setRenaming] = useState<{
        id: string;
        title: string;
        examCode: string;
        url: string;
    } | null>(null);

    useEffect(() => {
        let stopped = false;
        let timer: ReturnType<typeof setTimeout>;
        const poll = async () => {
            try {
                const state = await desktopApi().get_snapshot();
                if (!stopped) {
                    setSnapshot(state);
                    setReady(true);
                    setNow(Date.now());
                }
            } catch (reason) {
                if (!stopped) setError(String(reason));
            }
            if (!stopped) timer = setTimeout(poll, 1000);
        };
        let connected = false;
        const connect = () => {
            if (connected || !bridgeReady()) return;
            connected = true;
            void poll();
        };
        window.addEventListener("pywebviewready", connect);
        connect();
        return () => {
            stopped = true;
            clearTimeout(timer);
            window.removeEventListener("pywebviewready", connect);
        };
    }, []);

    useEffect(() => {
        if (tab !== "pairing" || !ready || hosts !== null) return;
        void loadHosts();
    }, [tab, ready, hosts]);

    async function loadHosts() {
        try {
            const found = await desktopApi().network_hosts();
            setHosts(found);
            setSelectedHost(found[0]?.address ?? "");
        } catch (reason) {
            setHosts([]);
            setError(reason instanceof Error ? reason.message : String(reason));
        }
    }

    async function act<T>(
        action: () => Promise<T>,
        success: string | ((result: T) => string) = "",
    ) {
        setBusy(true);
        setError("");
        setNotice("");
        try {
            const result = await action();
            setSnapshot(await desktopApi().get_snapshot());
            setNotice(
                typeof success === "function" ? success(result) : success,
            );
        } catch (reason) {
            setError(reason instanceof Error ? reason.message : String(reason));
        } finally {
            setBusy(false);
        }
    }

    async function detectIdentity(force = false) {
        const source = url.trim();
        const key = `${language} ${source}`;
        if (!source || detecting || (!force && identityFor === key)) return;
        setDetecting(true);
        setError("");
        try {
            const identity = await desktopApi().detect_course(source, language);
            setIdentityFor(key);
            setExamCode(identity.examCode);
            if (identity.officialTitle) setTitle(identity.officialTitle);
        } catch (reason) {
            setError(reason instanceof Error ? reason.message : String(reason));
        } finally {
            setDetecting(false);
        }
    }

    const codeValid =
        examCode.trim() === "" || EXAM_CODE.test(examCode.trim().toUpperCase());
    const phonePaired = Boolean(snapshot.pairing.phonePaired);

    function sendToPhone(id: string) {
        void act(
            () => desktopApi().send_to_phone(id),
            (result) =>
                result.phonePaired ? t("send.paired") : t("send.unpaired"),
        );
    }

    setUiLanguage(snapshot.ui?.language ?? "de");
    const languageSetting = snapshot.ui?.setting ?? "system";
    const languageNames = { de: "Deutsch", en: "English" } as const;

    const current = snapshot.jobs.find(isActive) ?? snapshot.jobs[0];
    const running = snapshot.jobs.find(isActive);
    const waitingForPairing =
        snapshot.pairing.active &&
        !snapshot.pairing.paired &&
        !phonePaired &&
        snapshot.jobs.some((job) => job.delivery?.state === "waiting");
    const label = (job: Job) =>
        courseLabel(job.examCode, job.courseTitle || job.title);
    const active = snapshot.jobs.some(isActive);
    const packages = snapshot.jobs.filter((job) => job.status === "completed");
    const drafts = snapshot.jobs.filter(
        (job) => !isActive(job) && job.status !== "completed",
    );

    return (
        <div className="shell">
            <aside className="sidebar">
                <div className="brand">
                    <img src={logo} alt={t("brand.logo")} />
                    <div>
                        LearnOnTheRoad<span>STUDIO</span>
                    </div>
                </div>
                <p className="eyebrow workspace">{t("brand.workspace")}</p>
                <nav aria-label={t("nav.label")}>
                    {tabs.map((item) => (
                        <button
                            key={item.id}
                            className={tab === item.id ? "nav active" : "nav"}
                            aria-current={tab === item.id ? "page" : undefined}
                            onClick={() => setTab(item.id)}
                        >
                            <span aria-hidden="true">{item.icon}</span>
                            {t(item.label)}
                        </button>
                    ))}
                </nav>
                {running ? (
                    <button
                        className="mini-progress"
                        onClick={() => setTab("studio")}
                        title={`${label(running)} – ${running.message}`}
                    >
                        <span className="spinner" aria-hidden="true" />
                        <span className="mini-text">
                            <strong>
                                {t("mini.running", {
                                    progress: running.progress,
                                })}
                            </strong>
                            <span>{label(running)}</span>
                        </span>
                        <progress
                            max={100}
                            value={running.progress}
                            aria-label={t("mini.background")}
                        />
                    </button>
                ) : null}
                <div className="local-note">
                    <span className="dot" /> {t("side.local")}
                    <p>
                        {t("side.tagline1")}
                        <br />
                        {t("side.tagline2")}
                    </p>
                </div>
                <div className="version">
                    LearnOnTheRoad Studio · Windows ·{" "}
                    {snapshot.update?.current ?? "…"}
                </div>
            </aside>
            <main>
                <header>
                    <span>PC → Android</span>
                    <span className="pill">LOCAL FIRST</span>
                </header>
                <div className="page-title">
                    <div>
                        <p className="eyebrow">{t("header.eyebrow")}</p>
                        <h1>
                            {t(
                                tabs.find((item) => item.id === tab)?.label ??
                                    "tab.studio",
                            )}
                        </h1>
                    </div>
                    <span className="connection">
                        <span className={ready ? "dot" : "dot offline"} />
                        {ready ? t("header.connected") : t("header.connecting")}
                    </span>
                </div>
                {error ? (
                    <div role="alert" className="alert">
                        {error}
                    </div>
                ) : null}
                {notice ? (
                    <div role="status" className="notice">
                        {notice}
                    </div>
                ) : null}

                {waitingForPairing ? (
                    <section
                        className="card inline-pair"
                        aria-label={t("inlinePair.label")}
                    >
                        <img
                            className="qr"
                            src={snapshot.pairing.qr}
                            alt={t("qr.alt")}
                        />
                        <div>
                            <p className="eyebrow">{t("inlinePair.eyebrow")}</p>
                            <h2>{t("inlinePair.title")}</h2>
                            <p>{t("inlinePair.text")}</p>
                            <p className="hint">{snapshot.pairing.address}</p>
                        </div>
                    </section>
                ) : null}

                {tab === "studio" ? (
                    <>
                        <section className="hero">
                            <div className="hero-mark" aria-hidden="true">
                                ▶
                            </div>
                            <div>
                                <h2>{t("hero.title")}</h2>
                                <p>
                                    {t("hero.text1")}
                                    <br />
                                    {t("hero.text2")}
                                </p>
                            </div>
                        </section>
                        <div className="columns">
                            <section className="card">
                                <p className="eyebrow">{t("form.eyebrow")}</p>
                                <h2>{t("form.title")}</h2>
                                <form
                                    onSubmit={(event) => {
                                        event.preventDefault();
                                        const touched = identityFor !== "";
                                        void act(() =>
                                            desktopApi().start_build(
                                                url,
                                                language,
                                                title.trim() || null,
                                                touched || examCode.trim()
                                                    ? examCode
                                                          .trim()
                                                          .toUpperCase()
                                                    : null,
                                                instructions.trim() || null,
                                                chapterParallelism,
                                                voice,
                                            ),
                                        );
                                    }}
                                >
                                    <label htmlFor="course-url">
                                        {t("form.url")}
                                    </label>
                                    <input
                                        id="course-url"
                                        type="url"
                                        required
                                        maxLength={2048}
                                        value={url}
                                        onChange={(event) => {
                                            setUrl(event.target.value);
                                            setIdentityFor("");
                                            setTitle("");
                                            setExamCode("");
                                        }}
                                        onBlur={() => void detectIdentity()}
                                        placeholder={t("form.urlPlaceholder")}
                                    />
                                    <p className="hint">{t("form.urlHint")}</p>
                                    <label htmlFor="language">
                                        {t("form.language")}
                                    </label>
                                    <select
                                        id="language"
                                        value={language}
                                        onChange={(event) => {
                                            setLanguage(event.target.value);
                                            setVoice(
                                                defaultVoice(
                                                    event.target.value,
                                                ),
                                            );
                                        }}
                                    >
                                        <option value="de">Deutsch</option>
                                        <option value="en">English</option>
                                    </select>
                                    <label htmlFor="voice">
                                        {t("form.voice")}
                                    </label>
                                    <select
                                        id="voice"
                                        aria-describedby="voice-hint"
                                        value={voice}
                                        onChange={(event) =>
                                            setVoice(
                                                event.target.value as Voice,
                                            )
                                        }
                                    >
                                        {(VOICES[language] ?? VOICES.de).map(
                                            (option) => (
                                                <option
                                                    key={option.gender}
                                                    value={option.gender}
                                                >
                                                    {voiceLabel(
                                                        language,
                                                        option.gender,
                                                    )}
                                                </option>
                                            ),
                                        )}
                                    </select>
                                    <p className="hint" id="voice-hint">
                                        {t("form.voiceHint")}
                                    </p>
                                    <label htmlFor="chapter-parallelism">
                                        {t("form.parallelism")}
                                    </label>
                                    <select
                                        id="chapter-parallelism"
                                        value={chapterParallelism}
                                        onChange={(event) =>
                                            setChapterParallelism(
                                                Number(event.target.value),
                                            )
                                        }
                                    >
                                        {[2, 3, 4, 5].map((count) => (
                                            <option key={count} value={count}>
                                                {count}
                                            </option>
                                        ))}
                                    </select>
                                    <p className="hint">
                                        {t("form.parallelismHint")}
                                    </p>
                                    <div className="identity-row">
                                        <div>
                                            <label htmlFor="exam-code">
                                                {t("form.examCode")}
                                            </label>
                                            <input
                                                id="exam-code"
                                                value={examCode}
                                                maxLength={10}
                                                aria-invalid={!codeValid}
                                                onChange={(event) => {
                                                    setExamCode(
                                                        event.target.value.toUpperCase(),
                                                    );
                                                    setIdentityFor(
                                                        (key) =>
                                                            key || "edited",
                                                    );
                                                }}
                                                placeholder="GH-200"
                                            />
                                        </div>
                                        <div>
                                            <label htmlFor="course-title">
                                                {t("form.courseTitle")}
                                            </label>
                                            <input
                                                id="course-title"
                                                value={title}
                                                maxLength={200}
                                                onChange={(event) =>
                                                    setTitle(event.target.value)
                                                }
                                                placeholder={t(
                                                    "form.titlePlaceholder",
                                                )}
                                            />
                                        </div>
                                    </div>
                                    <p
                                        className={
                                            codeValid ? "hint" : "hint invalid"
                                        }
                                    >
                                        {detecting
                                            ? t("form.detecting")
                                            : codeValid
                                              ? t("form.identityHint")
                                              : t("form.codeInvalid")}{" "}
                                        {url.trim() && !detecting ? (
                                            <button
                                                type="button"
                                                className="link"
                                                onClick={() =>
                                                    void detectIdentity(true)
                                                }
                                            >
                                                {t("form.detect")}
                                            </button>
                                        ) : null}
                                    </p>
                                    <label htmlFor="instructions">
                                        {t("form.instructions")}
                                    </label>
                                    <textarea
                                        id="instructions"
                                        rows={4}
                                        maxLength={MAX_INSTRUCTIONS}
                                        value={instructions}
                                        onChange={(event) =>
                                            setInstructions(event.target.value)
                                        }
                                        placeholder={t(
                                            "form.instructionsPlaceholder",
                                        )}
                                    />
                                    <p className="hint counter">
                                        {t("form.instructionsHint")}{" "}
                                        <span>
                                            {instructions.length} /{" "}
                                            {MAX_INSTRUCTIONS}
                                        </span>
                                    </p>
                                    <button
                                        className="primary full"
                                        disabled={
                                            !ready ||
                                            busy ||
                                            active ||
                                            !codeValid
                                        }
                                        type="submit"
                                    >
                                        {t("form.submit")} <span>→</span>
                                    </button>
                                    <p className="hint">{t("form.footer")}</p>
                                </form>
                            </section>
                            <ProductionCard
                                onDelete={setDeleting}
                                job={current}
                                now={now}
                                busy={busy}
                                onCancel={(id) =>
                                    void act(() =>
                                        desktopApi().cancel_build(id),
                                    )
                                }
                                onResume={(id) =>
                                    void act(
                                        () => desktopApi().resume_build(id),
                                        t("studio.resumed"),
                                    )
                                }
                                phonePaired={phonePaired}
                                onSend={sendToPhone}
                                onDiscard={(id) =>
                                    void act(async () => {
                                        const request =
                                            await desktopApi().discard_build(
                                                id,
                                            );
                                        setUrl(request.url);
                                        setLanguage(request.language);
                                        setVoice(
                                            request.voice ||
                                                defaultVoice(request.language),
                                        );
                                    }, t("studio.discarded"))
                                }
                            />
                        </div>
                        <div className="bottom-note">
                            <span>↻</span>
                            <div>
                                <strong>{t("studio.pauseTitle")}</strong>
                                <p>{t("studio.pauseText")}</p>
                            </div>
                        </div>
                    </>
                ) : null}

                {tab === "library" && previewing ? (
                    <Player
                        key={previewing}
                        jobId={previewing}
                        onClose={() => setPreviewing("")}
                    />
                ) : null}
                {tab === "library" && !previewing ? (
                    <>
                        <section className="section-head">
                            <div>
                                <h2>
                                    {t("library.title")}{" "}
                                    <span className="count">
                                        {packages.length}
                                    </span>
                                </h2>
                                <p>{t("library.subtitle")}</p>
                            </div>
                            <button
                                className="secondary"
                                disabled={busy}
                                onClick={() =>
                                    void act(() => desktopApi().open_library())
                                }
                            >
                                {t("library.explorer")}
                            </button>
                        </section>
                        {packages.length === 0 ? (
                            <section className="card empty">
                                <h2>{t("library.emptyTitle")}</h2>
                                <p>{t("library.emptyText")}</p>
                                <button
                                    className="primary"
                                    onClick={() => setTab("studio")}
                                >
                                    {t("library.emptyAction")}
                                </button>
                            </section>
                        ) : (
                            <div className="package-grid">
                                {packages.map((job) => (
                                    <article
                                        className="card package"
                                        key={job.id}
                                    >
                                        <div
                                            className="cover"
                                            aria-hidden="true"
                                        >
                                            ▶
                                            <span>
                                                LEARNONTHEROAD /{" "}
                                                {job.language.toUpperCase()}
                                            </span>
                                        </div>
                                        <h2
                                            title={
                                                job.officialTitle || undefined
                                            }
                                        >
                                            {courseLabel(
                                                job.examCode,
                                                job.title,
                                            )}
                                        </h2>
                                        <p>
                                            {t("library.meta", {
                                                chapters: job.chapterCount,
                                                minutes: Math.ceil(
                                                    job.durationMs / 60000,
                                                ),
                                                language:
                                                    job.language.toUpperCase(),
                                            })}
                                        </p>
                                        {job.voice ? (
                                            <p className="hint">
                                                {t("library.voice", {
                                                    voice: voiceLabel(
                                                        job.language,
                                                        job.voice,
                                                    ),
                                                })}
                                            </p>
                                        ) : null}
                                        <p className="hint">
                                            {t("library.signed", {
                                                date: new Date(
                                                    job.created,
                                                ).toLocaleDateString(locale()),
                                            })}
                                        </p>
                                        {job.url ? (
                                            <p className="source">
                                                <span title={job.url}>
                                                    {shortUrl(job.url)}
                                                </span>{" "}
                                                <button
                                                    type="button"
                                                    className="link"
                                                    onClick={() =>
                                                        void act(() =>
                                                            desktopApi().open_source(
                                                                job.id,
                                                            ),
                                                        )
                                                    }
                                                >
                                                    {t("library.openOriginal")}
                                                </button>
                                            </p>
                                        ) : null}
                                        {job.instructions ? (
                                            <details className="notes">
                                                <summary>
                                                    {t("library.notes")}
                                                </summary>
                                                <p>{job.instructions}</p>
                                            </details>
                                        ) : null}
                                        {job.delivery ? (
                                            <p
                                                className="delivery"
                                                role="status"
                                            >
                                                {deliveryText(
                                                    job.delivery,
                                                    phonePaired,
                                                )}
                                            </p>
                                        ) : null}
                                        {renaming?.id === job.id ? (
                                            <form
                                                className="rename"
                                                onSubmit={(event) => {
                                                    event.preventDefault();
                                                    void act(
                                                        () =>
                                                            desktopApi().rename_course(
                                                                job.id,
                                                                renaming.title,
                                                                renaming.examCode,
                                                                changedUrl(
                                                                    renaming.url,
                                                                    job.url,
                                                                ),
                                                            ),
                                                        t("library.renamed"),
                                                    ).then(() =>
                                                        setRenaming(null),
                                                    );
                                                }}
                                            >
                                                <label
                                                    htmlFor={`code-${job.id}`}
                                                >
                                                    {t("form.examCode")}
                                                </label>
                                                <input
                                                    id={`code-${job.id}`}
                                                    value={renaming.examCode}
                                                    maxLength={10}
                                                    placeholder="GH-200"
                                                    onChange={(event) =>
                                                        setRenaming({
                                                            ...renaming,
                                                            examCode:
                                                                event.target.value.toUpperCase(),
                                                        })
                                                    }
                                                />
                                                <label
                                                    htmlFor={`title-${job.id}`}
                                                >
                                                    {t("form.courseTitle")}
                                                </label>
                                                <input
                                                    id={`title-${job.id}`}
                                                    value={renaming.title}
                                                    maxLength={200}
                                                    required
                                                    onChange={(event) =>
                                                        setRenaming({
                                                            ...renaming,
                                                            title: event.target
                                                                .value,
                                                        })
                                                    }
                                                />
                                                {job.officialTitle ? (
                                                    <p className="hint">
                                                        {t("library.original", {
                                                            title: job.officialTitle,
                                                        })}
                                                    </p>
                                                ) : null}
                                                <label
                                                    htmlFor={`url-${job.id}`}
                                                >
                                                    {t("library.sourceUrl")}
                                                </label>
                                                <input
                                                    id={`url-${job.id}`}
                                                    type="url"
                                                    value={renaming.url}
                                                    maxLength={2048}
                                                    aria-invalid={
                                                        !urlOk(renaming.url)
                                                    }
                                                    onChange={(event) =>
                                                        setRenaming({
                                                            ...renaming,
                                                            url: event.target
                                                                .value,
                                                        })
                                                    }
                                                />
                                                <div className="actions">
                                                    <button
                                                        className="primary"
                                                        disabled={
                                                            busy ||
                                                            !renaming.title.trim() ||
                                                            !urlOk(
                                                                renaming.url,
                                                            ) ||
                                                            !(
                                                                renaming.examCode.trim() ===
                                                                    "" ||
                                                                EXAM_CODE.test(
                                                                    renaming.examCode.trim(),
                                                                )
                                                            )
                                                        }
                                                    >
                                                        {t("library.save")}
                                                    </button>
                                                    <button
                                                        type="button"
                                                        className="secondary"
                                                        onClick={() =>
                                                            setRenaming(null)
                                                        }
                                                    >
                                                        {t("common.cancel")}
                                                    </button>
                                                </div>
                                            </form>
                                        ) : (
                                            <div className="actions">
                                                <button
                                                    className="primary"
                                                    disabled={
                                                        busy ||
                                                        job.delivery?.state ===
                                                            "transferring" ||
                                                        job.delivery?.state ===
                                                            "sent"
                                                    }
                                                    onClick={() =>
                                                        sendToPhone(job.id)
                                                    }
                                                >
                                                    {job.delivery?.state ===
                                                    "received"
                                                        ? t("send.again")
                                                        : t("send.button")}{" "}
                                                    <span>→</span>
                                                </button>
                                                <button
                                                    className="secondary"
                                                    disabled={busy}
                                                    onClick={() =>
                                                        setRenaming({
                                                            id: job.id,
                                                            title: job.title,
                                                            examCode:
                                                                job.examCode ??
                                                                "",
                                                            url: job.url,
                                                        })
                                                    }
                                                >
                                                    {t("library.rename")}
                                                </button>
                                                <button
                                                    className="secondary"
                                                    disabled={busy}
                                                    onClick={() =>
                                                        setPreviewing(job.id)
                                                    }
                                                >
                                                    {t("library.listen")}
                                                </button>
                                                <button
                                                    className="danger"
                                                    disabled={busy}
                                                    onClick={() =>
                                                        setDeleting(job)
                                                    }
                                                >
                                                    {t("common.delete")}
                                                </button>
                                            </div>
                                        )}
                                    </article>
                                ))}
                            </div>
                        )}
                        {drafts.length > 0 ? (
                            <section className="drafts">
                                <h2>{t("library.drafts")}</h2>
                                {drafts.map((job) => (
                                    <article
                                        className="card draft"
                                        key={job.id}
                                    >
                                        <div>
                                            <strong>{job.title}</strong>
                                            <p className="source">{job.url}</p>
                                            <p className="hint">
                                                {job.message}
                                            </p>
                                        </div>
                                        <button
                                            className="secondary"
                                            disabled={busy || active}
                                            onClick={() =>
                                                void act(() =>
                                                    desktopApi().resume_build(
                                                        job.id,
                                                    ),
                                                )
                                            }
                                        >
                                            {t("library.resume")}
                                        </button>
                                        <button
                                            className="danger"
                                            disabled={busy}
                                            onClick={() => setDeleting(job)}
                                        >
                                            {t("common.delete")}
                                        </button>
                                    </article>
                                ))}
                            </section>
                        ) : null}
                    </>
                ) : null}

                {tab === "pairing" ? (
                    <div className="columns">
                        <section className="card">
                            <p className="eyebrow">{t("pair.eyebrow")}</p>
                            <h2>{t("pair.title")}</h2>
                            <ol className="instructions">
                                <li>{t("pair.step1")}</li>
                                <li>{t("pair.step2")}</li>
                                <li>{t("pair.step3")}</li>
                                <li>{t("pair.step4")}</li>
                            </ol>
                            <form
                                onSubmit={(event) => {
                                    event.preventDefault();
                                    void act(() =>
                                        desktopApi().start_pairing(
                                            host.trim() || selectedHost,
                                        ),
                                    );
                                }}
                            >
                                {hosts === null ? (
                                    <p className="hint">
                                        {t("pair.detecting")}
                                    </p>
                                ) : hosts.length > 0 ? (
                                    <p className="detected-host">
                                        <span className="dot" />{" "}
                                        {t("pair.detected")}{" "}
                                        <strong>
                                            {host.trim() ||
                                                hosts.find(
                                                    (item) =>
                                                        item.address ===
                                                        selectedHost,
                                                )?.label}
                                        </strong>
                                    </p>
                                ) : (
                                    <p className="hint">{t("pair.noHost")}</p>
                                )}
                                <details
                                    className="advanced"
                                    open={hosts?.length === 0 || undefined}
                                >
                                    <summary>{t("pair.advanced")}</summary>
                                    {hosts && hosts.length > 1 ? (
                                        <>
                                            <label htmlFor="network-host">
                                                {t("pair.network")}
                                            </label>
                                            <select
                                                id="network-host"
                                                value={selectedHost}
                                                disabled={
                                                    snapshot.pairing.active ||
                                                    host.trim() !== ""
                                                }
                                                onChange={(event) =>
                                                    setSelectedHost(
                                                        event.target.value,
                                                    )
                                                }
                                            >
                                                {hosts.map((item) => (
                                                    <option
                                                        key={item.address}
                                                        value={item.address}
                                                    >
                                                        {item.label}
                                                        {item.gateway
                                                            ? t(
                                                                  "pair.recommended",
                                                              )
                                                            : ""}
                                                    </option>
                                                ))}
                                            </select>
                                        </>
                                    ) : null}
                                    <label htmlFor="host">
                                        {t("pair.manual")}
                                    </label>
                                    <input
                                        id="host"
                                        value={host}
                                        disabled={snapshot.pairing.active}
                                        onChange={(event) =>
                                            setHost(event.target.value)
                                        }
                                        placeholder="192.168.1.20"
                                    />
                                    <p className="hint">
                                        {t("pair.manualHint")}
                                    </p>
                                    <button
                                        type="button"
                                        className="secondary"
                                        disabled={snapshot.pairing.active}
                                        onClick={() => void loadHosts()}
                                    >
                                        {t("pair.rescan")}
                                    </button>
                                </details>
                                {!snapshot.pairing.active ? (
                                    <button
                                        className="primary"
                                        disabled={busy || !ready}
                                    >
                                        {t("pair.start")}
                                    </button>
                                ) : null}
                            </form>
                            {phonePaired ? (
                                <div className="phone-status">
                                    <p className="detected-host">
                                        <span className="dot" />{" "}
                                        {t("pair.phonePaired")}
                                        {snapshot.pairing.phoneSeen
                                            ? t("pair.lastSeen", {
                                                  time: new Date(
                                                      snapshot.pairing
                                                          .phoneSeen,
                                                  ).toLocaleString(locale()),
                                              })
                                            : ""}
                                    </p>
                                    <button
                                        className="secondary"
                                        disabled={busy}
                                        onClick={() =>
                                            void act(
                                                () =>
                                                    desktopApi().forget_phone(),
                                                t("pair.forgotten"),
                                            )
                                        }
                                    >
                                        {t("pair.forget")}
                                    </button>
                                </div>
                            ) : null}
                            {snapshot.pairing.active ? (
                                <button
                                    className="secondary"
                                    disabled={busy}
                                    onClick={() =>
                                        void act(() =>
                                            desktopApi().stop_pairing(),
                                        )
                                    }
                                >
                                    {t("pair.stop")}
                                </button>
                            ) : null}
                            <p className="hint">
                                {t("pair.security1")}
                                <br />
                                {t("pair.security2")}
                            </p>
                        </section>
                        <section className="card qr-panel">
                            {snapshot.pairing.active ? (
                                <>
                                    <h2>
                                        {snapshot.pairing.paired
                                            ? t("pair.phonePaired")
                                            : t("pair.scan")}
                                    </h2>
                                    {!snapshot.pairing.paired ? (
                                        <img
                                            className="qr"
                                            src={snapshot.pairing.qr}
                                            alt={t("qr.alt")}
                                        />
                                    ) : (
                                        <div className="paired-symbol">✓</div>
                                    )}
                                    <p>{snapshot.pairing.address}</p>
                                    <p className="hint">
                                        {snapshot.pairing.paired
                                            ? t("pair.another")
                                            : t("pair.secret")}
                                    </p>
                                </>
                            ) : (
                                <>
                                    <div
                                        className="pair-placeholder"
                                        aria-hidden="true"
                                    >
                                        ⇄
                                    </div>
                                    <h2>{t("pair.offTitle")}</h2>
                                    <p>{t("pair.offText")}</p>
                                </>
                            )}
                        </section>
                    </div>
                ) : null}

                {tab === "settings" ? (
                    <>
                        {snapshot.update ? (
                            <UpdateCard
                                update={snapshot.update}
                                active={active}
                                busy={busy}
                                act={act}
                            />
                        ) : null}
                        <section className="card language-card">
                            <p className="eyebrow">
                                {t("settings.languageEyebrow")}
                            </p>
                            <h2>{t("settings.languageTitle")}</h2>
                            <label htmlFor="ui-language">
                                {t("settings.languageLabel")}
                            </label>
                            <select
                                id="ui-language"
                                value={languageSetting}
                                disabled={busy}
                                onChange={(event) => {
                                    const setting = event.target
                                        .value as LanguageSetting;
                                    void act(() =>
                                        desktopApi().set_ui_language(setting),
                                    );
                                }}
                            >
                                <option value="system">
                                    {t("settings.languageSystem", {
                                        language:
                                            languageNames[
                                                snapshot.ui?.system ??
                                                    uiLanguage()
                                            ],
                                    })}
                                </option>
                                <option value="de">Deutsch</option>
                                <option value="en">English</option>
                            </select>
                            <p className="hint">{t("settings.languageHint")}</p>
                        </section>
                        <div className="columns">
                            <section className="card">
                                <p className="eyebrow">{t("auth.eyebrow")}</p>
                                <h2>{t("auth.title")}</h2>
                                <p>{t("auth.text")}</p>
                                <div className="actions">
                                    <button
                                        className="secondary"
                                        disabled={busy}
                                        onClick={() =>
                                            void act(
                                                () => desktopApi().login(),
                                                t("auth.loginStarted"),
                                            )
                                        }
                                    >
                                        {t("auth.login")}
                                    </button>
                                    <button
                                        className="secondary"
                                        disabled={busy}
                                        onClick={() =>
                                            void act(async () => {
                                                const result =
                                                    await desktopApi().auth_status();
                                                setAuth(
                                                    result.authenticated
                                                        ? t("auth.signedIn", {
                                                              source: result.storedToken
                                                                  ? t(
                                                                        "auth.vault",
                                                                    )
                                                                  : "Copilot CLI",
                                                          })
                                                        : t("auth.signedOut"),
                                                );
                                            })
                                        }
                                    >
                                        {t("auth.check")}
                                    </button>
                                </div>
                                <p className="auth-state" role="status">
                                    {auth ?? t("auth.unchecked")}
                                </p>
                                <p className="hint">{t("auth.hint")}</p>
                            </section>
                            <section className="card">
                                <p className="eyebrow">{t("token.eyebrow")}</p>
                                <h2>{t("token.title")}</h2>
                                <form
                                    onSubmit={(event) => {
                                        event.preventDefault();
                                        const value = token;
                                        setToken("");
                                        void act(
                                            () =>
                                                desktopApi().save_token(value),
                                            t("token.saved"),
                                        );
                                    }}
                                >
                                    <label htmlFor="token">
                                        {t("token.label")}
                                    </label>
                                    <input
                                        id="token"
                                        type="password"
                                        autoComplete="off"
                                        maxLength={4096}
                                        value={token}
                                        onChange={(event) =>
                                            setToken(event.target.value)
                                        }
                                        placeholder={t("token.placeholder")}
                                    />
                                    <div className="actions">
                                        <button
                                            className="primary"
                                            disabled={busy || !token}
                                        >
                                            {t("token.save")}
                                        </button>
                                        <button
                                            className="secondary"
                                            type="button"
                                            disabled={busy}
                                            onClick={() =>
                                                void act(
                                                    () =>
                                                        desktopApi().delete_token(),
                                                    t("token.removed"),
                                                )
                                            }
                                        >
                                            {t("token.remove")}
                                        </button>
                                    </div>
                                </form>
                                <p className="hint">{t("token.hint")}</p>
                            </section>
                        </div>
                        <section className="card logs">
                            <h2>{t("logs.title")}</h2>
                            <p className="hint">{t("logs.hint")}</p>
                            <pre aria-label={t("logs.label")}>
                                {snapshot.logs.length
                                    ? snapshot.logs.join("\n")
                                    : t("logs.empty")}
                            </pre>
                        </section>
                    </>
                ) : null}
                <footer>
                    {t("footer.text")}
                    <span>harrybin / LearnOnTheRoad</span>
                </footer>
            </main>
            {deleting ? (
                <div className="modal-backdrop">
                    <div
                        className="card modal"
                        role="alertdialog"
                        aria-modal="true"
                        aria-labelledby="delete-title"
                        aria-describedby="delete-text"
                    >
                        <h2 id="delete-title">
                            {t("delete.title", { label: label(deleting) })}
                        </h2>
                        <div id="delete-text">
                            <p>
                                {deleting.status === "completed"
                                    ? t("delete.package")
                                    : t("delete.job")}
                            </p>
                            {isActive(deleting) ? (
                                <p className="warning">{t("delete.running")}</p>
                            ) : null}
                            <p className="hint">{t("delete.phone")}</p>
                        </div>
                        <div className="actions">
                            <button
                                className="danger"
                                disabled={busy}
                                onClick={() => {
                                    const target = deleting;
                                    void act(
                                        () =>
                                            desktopApi().delete_course(
                                                target.id,
                                                isActive(target),
                                            ),
                                        t("delete.done", {
                                            label: label(target),
                                        }),
                                    ).then(() => {
                                        setDeleting(null);
                                        if (previewing === target.id)
                                            setPreviewing("");
                                    });
                                }}
                            >
                                {isActive(deleting)
                                    ? t("delete.stopAndDelete")
                                    : t("delete.confirm")}
                            </button>
                            <button
                                className="secondary"
                                autoFocus
                                onClick={() => setDeleting(null)}
                            >
                                {t("common.cancel")}
                            </button>
                        </div>
                    </div>
                </div>
            ) : null}
        </div>
    );
}

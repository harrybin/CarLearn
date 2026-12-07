import { useEffect, useState } from "react";
import {
    courseLabel,
    deliveryText,
    desktopApi,
    EXAM_CODE,
    isActive,
    MAX_INSTRUCTIONS,
    shortUrl,
    urlOk,
    changedUrl,
    type HostCandidate,
    type Job,
    type Snapshot,
} from "./bridge";
import logo from "./assets/carlearn.svg";
import { ProductionCard } from "./ProductionCard";
import { Player } from "./Player";

type Tab = "studio" | "library" | "pairing" | "settings";
const tabs: { id: Tab; label: string; icon: string }[] = [
    { id: "studio", label: "Kurs erstellen", icon: "+" },
    { id: "library", label: "Bibliothek", icon: "▤" },
    { id: "pairing", label: "Handy koppeln", icon: "⇄" },
    { id: "settings", label: "Copilot & Logs", icon: "⚙" },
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
    const [host, setHost] = useState("");
    const [hosts, setHosts] = useState<HostCandidate[] | null>(null);
    const [selectedHost, setSelectedHost] = useState("");
    const [token, setToken] = useState("");
    const [auth, setAuth] = useState("Noch nicht geprüft");
    const [now, setNow] = useState(() => Date.now());
    const [title, setTitle] = useState("");
    const [examCode, setExamCode] = useState("");
    const [instructions, setInstructions] = useState("");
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
        const connect = () => {
            void poll();
        };
        window.addEventListener("pywebviewready", connect, { once: true });
        if (window.pywebview?.api) connect();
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
                result.phonePaired
                    ? "Freigegeben. Öffne CarLearn auf dem Handy im selben WLAN – der Kurs wird automatisch geladen."
                    : "Noch kein Handy gekoppelt: QR-Code mit der CarLearn-App scannen, danach lädt das Handy den Kurs automatisch.",
        );
    }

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
                    <img src={logo} alt="CarLearn Logo" />
                    <div>
                        CarLearn<span>STUDIO</span>
                    </div>
                </div>
                <p className="eyebrow workspace">DEIN LERN-WORKSPACE</p>
                <nav aria-label="Hauptnavigation">
                    {tabs.map((item) => (
                        <button
                            key={item.id}
                            className={tab === item.id ? "nav active" : "nav"}
                            aria-current={tab === item.id ? "page" : undefined}
                            onClick={() => setTab(item.id)}
                        >
                            <span aria-hidden="true">{item.icon}</span>
                            {item.label}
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
                                Produktion läuft · {running.progress}%
                            </strong>
                            <span>{label(running)}</span>
                        </span>
                        <progress
                            max={100}
                            value={running.progress}
                            aria-label="Produktion im Hintergrund"
                        />
                    </button>
                ) : null}
                <div className="local-note">
                    <span className="dot" /> Lokal auf deinem PC
                    <p>
                        Deine Stimme. Dein Tempo.
                        <br />
                        Dein Wissen für unterwegs.
                    </p>
                </div>
                <div className="version">CarLearn Studio · Windows · v0.1</div>
            </aside>
            <main>
                <header>
                    <span>PC → Android → Android Auto</span>
                    <span className="pill">LOCAL FIRST</span>
                </header>
                <div className="page-title">
                    <div>
                        <p className="eyebrow">WISSEN WIRD HÖRBAR</p>
                        <h1>{tabs.find((item) => item.id === tab)?.label}</h1>
                    </div>
                    <span className="connection">
                        <span className={ready ? "dot" : "dot offline"} />
                        {ready ? "Studio verbunden" : "Studio verbindet …"}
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
                        aria-label="Handy koppeln"
                    >
                        <img
                            className="qr"
                            src={snapshot.pairing.qr}
                            alt="Einmaliger QR-Code zur sicheren Studio-Kopplung"
                        />
                        <div>
                            <p className="eyebrow">EINMAL KOPPELN</p>
                            <h2>
                                Mit CarLearn scannen – dann geht der Kurs los.
                            </h2>
                            <p>
                                In der CarLearn-App „QR-Code scannen“ tippen.
                                Nach der Kopplung lädt das Handy wartende Kurse
                                automatisch. Beim nächsten Mal ist kein Scan
                                mehr nötig.
                            </p>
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
                                <h2>
                                    Dein nächster Aha-Moment. Für unterwegs.
                                </h2>
                                <p>
                                    Aus Microsoft Learn wird ein Hörkurs mit
                                    synchronen Visuals.
                                    <br />
                                    Audio und Bilder entstehen direkt hier auf
                                    deinem PC.
                                </p>
                            </div>
                        </section>
                        <div className="columns">
                            <section className="card">
                                <p className="eyebrow">01 / QUELLE</p>
                                <h2>Was möchtest du lernen?</h2>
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
                                            ),
                                        );
                                    }}
                                >
                                    <label htmlFor="course-url">
                                        Microsoft-Learn-URL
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
                                        placeholder="https://learn.microsoft.com/de-de/training/…"
                                    />
                                    <p className="hint">
                                        Zertifikat, Lernpfad, Modul oder
                                        einzelne Lerneinheit.
                                    </p>
                                    <label htmlFor="language">
                                        Sprache des Hörkurses
                                    </label>
                                    <select
                                        id="language"
                                        value={language}
                                        onChange={(event) =>
                                            setLanguage(event.target.value)
                                        }
                                    >
                                        <option value="de">Deutsch</option>
                                        <option value="en">English</option>
                                    </select>
                                    <div className="identity-row">
                                        <div>
                                            <label htmlFor="exam-code">
                                                Prüfungscode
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
                                                Kurstitel
                                            </label>
                                            <input
                                                id="course-title"
                                                value={title}
                                                maxLength={200}
                                                onChange={(event) =>
                                                    setTitle(event.target.value)
                                                }
                                                placeholder="Wird aus der Seite übernommen"
                                            />
                                        </div>
                                    </div>
                                    <p
                                        className={
                                            codeValid ? "hint" : "hint invalid"
                                        }
                                    >
                                        {detecting
                                            ? "Titel und Prüfungscode werden erkannt …"
                                            : codeValid
                                              ? "Leer lassen = automatisch erkennen. Beides später in der Bibliothek änderbar."
                                              : "Prüfungscode wie GH-200 oder AB-730 – oder leer lassen."}{" "}
                                        {url.trim() && !detecting ? (
                                            <button
                                                type="button"
                                                className="link"
                                                onClick={() =>
                                                    void detectIdentity(true)
                                                }
                                            >
                                                Erkennen
                                            </button>
                                        ) : null}
                                    </p>
                                    <label htmlFor="instructions">
                                        Hinweise zur Erstellung (optional)
                                    </label>
                                    <textarea
                                        id="instructions"
                                        rows={4}
                                        maxLength={MAX_INSTRUCTIONS}
                                        value={instructions}
                                        onChange={(event) =>
                                            setInstructions(event.target.value)
                                        }
                                        placeholder={
                                            "z. B. „Mehr Praxisbeispiele aus dem Alltag“\n„Prüfungsrelevante Begriffe wiederholen“\n„Kapitel kurz halten, Fachbegriffe auf Englisch lassen“"
                                        }
                                    />
                                    <p className="hint counter">
                                        Copilot berücksichtigt die Hinweise bei
                                        Struktur und Text.{" "}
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
                                        Hörkurs erstellen <span>→</span>
                                    </button>
                                    <p className="hint">
                                        Copilot erstellt die Inhalte. Piper
                                        spricht sie offline ein.
                                    </p>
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
                                        "Produktion wird fortgesetzt; fertige Kapitel werden übernommen.",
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
                                    }, "Verworfen. Quelle ist eingetragen – mit „Hörkurs erstellen“ neu starten.")
                                }
                            />
                        </div>
                        <div className="bottom-note">
                            <span>↻</span>
                            <div>
                                <strong>Eine Pause ist kein Neustart.</strong>
                                <p>
                                    Fertige Kapiteltexte und Audio bleiben
                                    erhalten. Nach einer Unterbrechung setzt
                                    „Produktion fortsetzen“ dort an.
                                </p>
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
                                    Deine Hörkurse{" "}
                                    <span className="count">
                                        {packages.length}
                                    </span>
                                </h2>
                                <p>Fertige, signierte Pakete für dein Handy.</p>
                            </div>
                            <button
                                className="secondary"
                                disabled={busy}
                                onClick={() =>
                                    void act(() => desktopApi().open_library())
                                }
                            >
                                Im Explorer öffnen ↗
                            </button>
                        </section>
                        {packages.length === 0 ? (
                            <section className="card empty">
                                <h2>Dein Wissen bekommt hier ein Zuhause.</h2>
                                <p>
                                    Erstelle deinen ersten Hörkurs. Fertige
                                    Pakete erscheinen automatisch.
                                </p>
                                <button
                                    className="primary"
                                    onClick={() => setTab("studio")}
                                >
                                    Ersten Kurs erstellen →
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
                                                CARLEARN /{" "}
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
                                            {job.chapterCount} Kapitel ·{" "}
                                            {Math.ceil(job.durationMs / 60000)}{" "}
                                            Min. · {job.language.toUpperCase()}
                                        </p>
                                        <p className="hint">
                                            Ed25519-signiert ·{" "}
                                            {new Date(
                                                job.created,
                                            ).toLocaleDateString("de-DE")}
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
                                                    Original öffnen ↗
                                                </button>
                                            </p>
                                        ) : null}
                                        {job.instructions ? (
                                            <details className="notes">
                                                <summary>
                                                    Hinweise zur Erstellung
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
                                                        "Umbenannt und neu signiert – ohne neue Produktion.",
                                                    ).then(() =>
                                                        setRenaming(null),
                                                    );
                                                }}
                                            >
                                                <label
                                                    htmlFor={`code-${job.id}`}
                                                >
                                                    Prüfungscode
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
                                                    Kurstitel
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
                                                        Original:{" "}
                                                        {job.officialTitle}
                                                    </p>
                                                ) : null}
                                                <label
                                                    htmlFor={`url-${job.id}`}
                                                >
                                                    Original-Adresse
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
                                                        Speichern
                                                    </button>
                                                    <button
                                                        type="button"
                                                        className="secondary"
                                                        onClick={() =>
                                                            setRenaming(null)
                                                        }
                                                    >
                                                        Abbrechen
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
                                                        ? "Erneut senden"
                                                        : "An Handy senden"}{" "}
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
                                                    Umbenennen
                                                </button>
                                                <button
                                                    className="secondary"
                                                    disabled={busy}
                                                    onClick={() =>
                                                        setPreviewing(job.id)
                                                    }
                                                >
                                                    Anhören ▶
                                                </button>
                                                <button
                                                    className="danger"
                                                    disabled={busy}
                                                    onClick={() =>
                                                        setDeleting(job)
                                                    }
                                                >
                                                    Löschen
                                                </button>
                                            </div>
                                        )}
                                    </article>
                                ))}
                            </div>
                        )}
                        {drafts.length > 0 ? (
                            <section className="drafts">
                                <h2>Entwürfe & unterbrochene Aufträge</h2>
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
                                            Fortsetzen ↻
                                        </button>
                                        <button
                                            className="danger"
                                            disabled={busy}
                                            onClick={() => setDeleting(job)}
                                        >
                                            Löschen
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
                            <p className="eyebrow">DEIN WISSEN GEHT MIT</p>
                            <h2>Vom PC aufs Handy.</h2>
                            <ol className="instructions">
                                <li>
                                    PC und Android-Handy mit demselben privaten
                                    WLAN verbinden.
                                </li>
                                <li>
                                    „Freigabe & QR-Code starten“ klicken. Die
                                    IP-Adresse dieses PCs wird automatisch
                                    erkannt und steckt im QR-Code.
                                </li>
                                <li>
                                    In der CarLearn-App auf dem Handy „QR-Code
                                    scannen“ tippen und den Code scannen. Ältere
                                    App: Code mit einer Scanner-App öffnen.
                                </li>
                                <li>
                                    Fertig: Die Kopplung bleibt gespeichert.
                                    Kurse schickst du in der Bibliothek mit „An
                                    Handy senden“.
                                </li>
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
                                        Netzwerkadresse wird erkannt …
                                    </p>
                                ) : hosts.length > 0 ? (
                                    <p className="detected-host">
                                        <span className="dot" /> Erkannt:{" "}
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
                                    <p className="hint">
                                        Keine private WLAN- oder LAN-Adresse
                                        gefunden. PC mit dem Heimnetz verbinden
                                        und neu suchen oder unter „Erweitert“
                                        eintragen.
                                    </p>
                                )}
                                <details
                                    className="advanced"
                                    open={hosts?.length === 0 || undefined}
                                >
                                    <summary>Erweitert</summary>
                                    {hosts && hosts.length > 1 ? (
                                        <>
                                            <label htmlFor="network-host">
                                                Netzwerk für die Kopplung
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
                                                            ? " – empfohlen"
                                                            : ""}
                                                    </option>
                                                ))}
                                            </select>
                                        </>
                                    ) : null}
                                    <label htmlFor="host">
                                        IPv4-Adresse manuell eingeben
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
                                        Nur nötig, wenn die erkannte Adresse
                                        nicht passt. Windows: Einstellungen →
                                        Netzwerk & Internet → Eigenschaften.
                                    </p>
                                    <button
                                        type="button"
                                        className="secondary"
                                        disabled={snapshot.pairing.active}
                                        onClick={() => void loadHosts()}
                                    >
                                        Netzwerk neu suchen
                                    </button>
                                </details>
                                {!snapshot.pairing.active ? (
                                    <button
                                        className="primary"
                                        disabled={busy || !ready}
                                    >
                                        Freigabe & QR-Code starten →
                                    </button>
                                ) : null}
                            </form>
                            {phonePaired ? (
                                <div className="phone-status">
                                    <p className="detected-host">
                                        <span className="dot" /> Handy gekoppelt
                                        {snapshot.pairing.phoneSeen
                                            ? ` · zuletzt gesehen ${new Date(snapshot.pairing.phoneSeen).toLocaleString("de-DE")}`
                                            : ""}
                                    </p>
                                    <button
                                        className="secondary"
                                        disabled={busy}
                                        onClick={() =>
                                            void act(
                                                () =>
                                                    desktopApi().forget_phone(),
                                                "Kopplung aufgehoben. Für ein Handy erneut den QR-Code scannen.",
                                            )
                                        }
                                    >
                                        Kopplung aufheben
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
                                    Freigabe stoppen
                                </button>
                            ) : null}
                            <p className="hint">
                                Port 8765 · TLS 1.2+ · Zertifikat-Pinning ·
                                Token erforderlich.
                                <br />
                                Firewall nur im privaten Netz freigeben. Kein
                                Cloud-Upload.
                            </p>
                        </section>
                        <section className="card qr-panel">
                            {snapshot.pairing.active ? (
                                <>
                                    <h2>
                                        {snapshot.pairing.paired
                                            ? "Handy gekoppelt"
                                            : "Mit CarLearn scannen"}
                                    </h2>
                                    {!snapshot.pairing.paired ? (
                                        <img
                                            className="qr"
                                            src={snapshot.pairing.qr}
                                            alt="Einmaliger QR-Code zur sicheren Studio-Kopplung"
                                        />
                                    ) : (
                                        <div className="paired-symbol">✓</div>
                                    )}
                                    <p>{snapshot.pairing.address}</p>
                                    <p className="hint">
                                        {snapshot.pairing.paired
                                            ? "Für ein weiteres Handy Freigabe stoppen und erneut starten."
                                            : "Der QR-Code ist ein Zugangsschlüssel. Nicht teilen oder fotografieren."}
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
                                    <h2>Nur an, wenn du es willst.</h2>
                                    <p>
                                        Die Netzwerkfreigabe ist standardmäßig
                                        aus.
                                    </p>
                                </>
                            )}
                        </section>
                    </div>
                ) : null}

                {tab === "settings" ? (
                    <>
                        <div className="columns">
                            <section className="card">
                                <p className="eyebrow">GITHUB COPILOT</p>
                                <h2>Deine Anmeldung</h2>
                                <p>
                                    Nutze deine bestehende Copilot-CLI-Anmeldung
                                    oder einen GitHub-Token mit
                                    Copilot-Berechtigung.
                                </p>
                                <div className="actions">
                                    <button
                                        className="secondary"
                                        disabled={busy}
                                        onClick={() =>
                                            void act(
                                                () => desktopApi().login(),
                                                "Anmeldung im separaten Copilot-Fenster abschließen, danach prüfen.",
                                            )
                                        }
                                    >
                                        Copilot anmelden ↗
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
                                                        ? `Angemeldet · ${result.storedToken ? "Windows-Tresor" : "Copilot CLI"}`
                                                        : "Nicht angemeldet",
                                                );
                                            })
                                        }
                                    >
                                        Anmeldung prüfen
                                    </button>
                                </div>
                                <p className="auth-state" role="status">
                                    {auth}
                                </p>
                                <p className="hint">
                                    Die erste Prüfung kann die Copilot-Laufzeit
                                    herunterladen und etwas dauern.
                                </p>
                            </section>
                            <section className="card">
                                <p className="eyebrow">
                                    OPTIONAL / WINDOWS-TRESOR
                                </p>
                                <h2>Token sicher hinterlegen</h2>
                                <form
                                    onSubmit={(event) => {
                                        event.preventDefault();
                                        const value = token;
                                        setToken("");
                                        void act(
                                            () =>
                                                desktopApi().save_token(value),
                                            "Token im Windows Credential Manager gespeichert.",
                                        );
                                    }}
                                >
                                    <label htmlFor="token">GitHub-Token</label>
                                    <input
                                        id="token"
                                        type="password"
                                        autoComplete="off"
                                        maxLength={4096}
                                        value={token}
                                        onChange={(event) =>
                                            setToken(event.target.value)
                                        }
                                        placeholder="Wird niemals zurückgelesen oder angezeigt"
                                    />
                                    <div className="actions">
                                        <button
                                            className="primary"
                                            disabled={busy || !token}
                                        >
                                            Sicher speichern
                                        </button>
                                        <button
                                            className="secondary"
                                            type="button"
                                            disabled={busy}
                                            onClick={() =>
                                                void act(
                                                    () =>
                                                        desktopApi().delete_token(),
                                                    "Gespeicherten Token entfernt.",
                                                )
                                            }
                                        >
                                            Token entfernen
                                        </button>
                                    </div>
                                </form>
                                <p className="hint">
                                    Nur im Windows Credential Manager, nie in
                                    Einstellungen, Paketen oder Logs. Die App
                                    zeigt gespeicherte Tokens nicht an.
                                </p>
                            </section>
                        </div>
                        <section className="card logs">
                            <h2>Studio-Protokoll</h2>
                            <p className="hint">
                                Lokale Phasenmeldungen, keine SDK-Debugausgaben
                                oder Zugangsdaten.
                            </p>
                            <pre aria-label="Protokoll">
                                {snapshot.logs.length
                                    ? snapshot.logs.join("\n")
                                    : "Noch keine Ereignisse."}
                            </pre>
                        </section>
                    </>
                ) : null}
                <footer>
                    Fürs Lernen gebaut. Nicht für die Cloud.
                    <span>harrybin / CarLearn</span>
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
                        <h2 id="delete-title">„{label(deleting)}“ löschen?</h2>
                        <div id="delete-text">
                            <p>
                                {deleting.status === "completed"
                                    ? "Das signierte Paket und alle Arbeitsdaten werden von diesem PC entfernt."
                                    : "Der Auftrag und seine Arbeitsdaten werden von diesem PC entfernt; ein Fortsetzen ist danach nicht mehr möglich."}
                            </p>
                            {isActive(deleting) ? (
                                <p className="warning">
                                    Die Produktion läuft gerade und wird dabei
                                    beendet.
                                </p>
                            ) : null}
                            <p className="hint">
                                Ein noch nicht abgeholter Versand ans Handy wird
                                zurückgezogen. Auf dem Handy bereits
                                gespeicherte Kurse bleiben erhalten.
                            </p>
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
                                        `Gelöscht: ${label(target)}`,
                                    ).then(() => {
                                        setDeleting(null);
                                        if (previewing === target.id)
                                            setPreviewing("");
                                    });
                                }}
                            >
                                {isActive(deleting)
                                    ? "Anhalten und löschen"
                                    : "Endgültig löschen"}
                            </button>
                            <button
                                className="secondary"
                                autoFocus
                                onClick={() => setDeleting(null)}
                            >
                                Abbrechen
                            </button>
                        </div>
                    </div>
                </div>
            ) : null}
        </div>
    );
}

// @vitest-environment jsdom
import {
    cleanup,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { ProductionCard } from "./ProductionCard";
import { Player } from "./Player";
import { UpdateCard } from "./UpdateCard";
import { activeCue, activeSegment, clampSeek, formatClock } from "./playback";
import type { DesktopApi, Job, Snapshot } from "./bridge";
import {
    chapterCounter,
    formatElapsed,
    isStalled,
    productionState,
    stageStatus,
} from "./production";
import { catalogs, setLanguage, type MessageKey } from "./i18n";

const state: Snapshot = {
    jobs: [],
    logs: [],
    pairing: { active: false },
    libraryPath: "test-library",
};

describe("confirmed Studio updates", () => {
    it("requires confirmation before installation", async () => {
        setLanguage("en");
        const api = installBridge();
        render(
            <UpdateCard
                update={{
                    state: "ready",
                    current: "1.0.0",
                    available: "1.1.0",
                    supported: true,
                }}
                active={false}
                busy={false}
                act={async (action) => {
                    await action();
                }}
            />,
        );
        fireEvent.click(
            screen.getByRole("button", { name: "Install and restart" }),
        );
        expect(api.install_update).not.toHaveBeenCalled();
        expect(screen.getByRole("dialog")).toBeTruthy();
        fireEvent.click(
            screen.getAllByRole("button", { name: "Install and restart" })[1],
        );
        await waitFor(() => expect(api.install_update).toHaveBeenCalledOnce());
    });

    it("blocks installation while a production is active", () => {
        setLanguage("en");
        installBridge();
        render(
            <UpdateCard
                update={{ state: "ready", current: "1.0.0", supported: true }}
                active={true}
                busy={false}
                act={async (action) => {
                    await action();
                }}
            />,
        );
        expect(
            (
                screen.getByRole("button", {
                    name: "Install and restart",
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(true);
        expect(screen.getByText(/Installation is blocked/)).toBeTruthy();
    });
});

function installBridge(snapshot = state) {
    const api: DesktopApi = {
        check_update: vi.fn().mockResolvedValue(undefined),
        download_update: vi.fn().mockResolvedValue(undefined),
        install_update: vi.fn().mockResolvedValue(undefined),
        get_snapshot: vi.fn().mockResolvedValue(snapshot),
        start_build: vi.fn().mockResolvedValue({}),
        cancel_build: vi.fn().mockResolvedValue(undefined),
        resume_build: vi.fn().mockResolvedValue({}),
        discard_build: vi.fn().mockResolvedValue({
            url: "https://learn.microsoft.com/de-de/training/x/",
            language: "de",
        }),
        save_token: vi.fn().mockResolvedValue(undefined),
        delete_token: vi.fn().mockResolvedValue(undefined),
        auth_status: vi
            .fn()
            .mockResolvedValue({ authenticated: true, storedToken: false }),
        login: vi.fn().mockResolvedValue(undefined),
        start_pairing: vi.fn().mockResolvedValue(undefined),
        network_hosts: vi.fn().mockResolvedValue([
            {
                address: "192.168.178.162",
                adapter: "Ethernet",
                kind: "ethernet",
                gateway: true,
                label: "192.168.178.162 · Ethernet (Ethernet)",
            },
            {
                address: "172.20.96.1",
                adapter: "vEthernet (Default Switch)",
                kind: "virtual",
                gateway: false,
                label: "172.20.96.1 · virtuell (vEthernet (Default Switch))",
            },
        ]),
        stop_pairing: vi.fn().mockResolvedValue(undefined),
        open_library: vi.fn().mockResolvedValue(undefined),
        detect_course: vi.fn().mockResolvedValue({
            examCode: "GH-200",
            officialTitle: "GitHub Actions",
        }),
        rename_course: vi.fn().mockResolvedValue({}),
        open_source: vi.fn().mockResolvedValue(""),
        delete_course: vi.fn().mockResolvedValue(undefined),
        preview_course: vi.fn().mockResolvedValue({
            jobId: "a".repeat(32),
            title: "GitHub Actions",
            examCode: "GH-200",
            language: "de",
            cover: "data:image/png;base64,Y292ZXI=",
            chapters: [
                {
                    id: "c1",
                    title: "Einführung",
                    durationMs: 60000,
                    segments: [
                        {
                            id: "s1",
                            text: "Erster Satz",
                            startMs: 0,
                            endMs: 30000,
                        },
                        {
                            id: "s2",
                            text: "Zweiter Satz",
                            startMs: 30000,
                            endMs: 60000,
                        },
                    ],
                    keyTakeaways: ["Merke dir das"],
                },
                {
                    id: "c2",
                    title: "Workflows",
                    durationMs: 1000,
                    segments: [],
                    keyTakeaways: [],
                },
            ],
        }),
        preview_chapter: vi.fn().mockResolvedValue({
            id: "c1",
            audio: "data:audio/mpeg;base64,SUQz",
            cues: [{ visualId: "v1", startMs: 10000, endMs: 40000 }],
            visuals: {
                v1: {
                    image: "data:image/png;base64,djE=",
                    title: "Trigger",
                    caption: "on: push",
                },
            },
        }),
        send_to_phone: vi.fn().mockResolvedValue({ phonePaired: true }),
        forget_phone: vi.fn().mockResolvedValue(undefined),
        set_ui_language: vi.fn().mockResolvedValue(undefined),
    };
    window.pywebview = { api };
    return api;
}

afterEach(() => {
    cleanup();
    delete window.pywebview;
});

describe("desktop actions", () => {
    it("waits for pywebview to fill its initially empty bridge", async () => {
        const api = installBridge();
        window.pywebview = { api: {} as DesktopApi };
        render(<App />);
        await new Promise((resolve) => setTimeout(resolve, 20));
        expect(document.body.textContent).not.toContain("is not a function");
        window.pywebview = { api };
        window.dispatchEvent(new Event("pywebviewready"));
        await screen.findByText("Studio verbunden");
        expect(api.get_snapshot).toHaveBeenCalled();
        expect(document.body.textContent).not.toContain("is not a function");
    });

    it("shows the renamed app and phone-first learning message", async () => {
        installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        expect(screen.getByAltText("LearnOnTheRoad Logo")).toBeTruthy();
        expect(
            screen.getByText(/Dein Wissen\. Auf deinem Handy\./),
        ).toBeTruthy();
        expect(document.body.textContent).not.toContain("CarLearn");
        expect(document.body.textContent).not.toContain("Android Auto");
    });

    it("submits selected URL and language to the native pipeline", async () => {
        const api = installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.change(screen.getByLabelText("Microsoft-Learn-URL"), {
            target: { value: "https://learn.microsoft.com/en-us/training/" },
        });
        fireEvent.change(screen.getByLabelText("Sprache des Hörkurses"), {
            target: { value: "en" },
        });
        const voice = screen.getByLabelText("Stimme") as HTMLSelectElement;
        expect(Array.from(voice.options, (option) => option.text)).toEqual([
            "Weiblich · Lessac",
            "Männlich · Norman",
        ]);
        expect(voice.value).toBe("female");
        fireEvent.change(voice, { target: { value: "male" } });
        fireEvent.click(
            screen.getByRole("button", { name: /Hörkurs erstellen/ }),
        );
        await waitFor(() =>
            expect(api.start_build).toHaveBeenCalledWith(
                "https://learn.microsoft.com/en-us/training/",
                "en",
                null,
                null,
                null,
                2,
                "male",
            ),
        );
    });

    it("prefills detected exam code and title and passes edits to the build", async () => {
        const api = installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        const source = screen.getByLabelText("Microsoft-Learn-URL");
        fireEvent.change(source, {
            target: {
                value: "https://learn.microsoft.com/de-de/credentials/certifications/github-actions/",
            },
        });
        fireEvent.blur(source);
        await waitFor(() =>
            expect(
                (screen.getByLabelText("Prüfungscode") as HTMLInputElement)
                    .value,
            ).toBe("GH-200"),
        );
        fireEvent.change(screen.getByLabelText("Kurstitel"), {
            target: { value: "Actions kompakt" },
        });
        fireEvent.change(screen.getByLabelText("Prüfungscode"), {
            target: { value: "gh-2" },
        });
        expect(
            (
                screen.getByRole("button", {
                    name: /Hörkurs erstellen/,
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(true);
        fireEvent.change(screen.getByLabelText("Prüfungscode"), {
            target: { value: "" },
        });
        fireEvent.click(
            screen.getByRole("button", { name: /Hörkurs erstellen/ }),
        );
        await waitFor(() =>
            expect(api.start_build).toHaveBeenCalledWith(
                "https://learn.microsoft.com/de-de/credentials/certifications/github-actions/",
                "de",
                "Actions kompakt",
                "",
                null,
                2,
                "male",
            ),
        );
    });

    it("clears token input after sending it and never renders it as text", async () => {
        const api = installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Einstellungen/ }));
        fireEvent.change(screen.getByLabelText("GitHub-Token"), {
            target: { value: "test-only-secret" },
        });
        fireEvent.click(
            screen.getByRole("button", { name: "Sicher speichern" }),
        );
        await waitFor(() =>
            expect(api.save_token).toHaveBeenCalledWith("test-only-secret"),
        );
        expect(
            (screen.getByLabelText("GitHub-Token") as HTMLInputElement).value,
        ).toBe("");
        expect(screen.queryByText("test-only-secret")).toBeNull();
    });

    it("renders untrusted errors as text, not markup", async () => {
        const api = installBridge();
        vi.mocked(api.start_build).mockRejectedValue(
            new Error('<img src=x onerror="bad()">'),
        );
        const { container } = render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.change(screen.getByLabelText("Microsoft-Learn-URL"), {
            target: { value: "https://learn.microsoft.com/en-us/training/" },
        });
        fireEvent.click(
            screen.getByRole("button", { name: /Hörkurs erstellen/ }),
        );
        expect((await screen.findByRole("alert")).textContent).toContain(
            "<img",
        );
        expect(container.querySelector("img[src=x]")).toBeNull();
    });

    it("starts pairing with one click on the detected address", async () => {
        const api = installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Handy koppeln/ }));
        await screen.findByText("192.168.178.162 · Ethernet (Ethernet)", {
            selector: "strong",
        });
        fireEvent.click(
            screen.getByRole("button", { name: /Freigabe & QR-Code starten/ }),
        );
        await waitFor(() =>
            expect(api.start_pairing).toHaveBeenCalledWith("192.168.178.162"),
        );
    });

    it("prefers a manual address from the advanced section", async () => {
        const api = installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Handy koppeln/ }));
        await screen.findByLabelText("Netzwerk für die Kopplung");
        fireEvent.change(
            screen.getByLabelText("IPv4-Adresse manuell eingeben"),
            {
                target: { value: " 10.0.0.5 " },
            },
        );
        fireEvent.click(
            screen.getByRole("button", { name: /Freigabe & QR-Code starten/ }),
        );
        await waitFor(() =>
            expect(api.start_pairing).toHaveBeenCalledWith("10.0.0.5"),
        );
    });
});

function job(overrides: Partial<Job>): Job {
    return {
        id: "a".repeat(32),
        url: "https://learn.microsoft.com/de-de/training/x/",
        language: "de",
        created: "2026-12-07T13:00:00Z",
        title: "Neuer Lernkurs",
        status: "running",
        progress: 1,
        stage: "crawl",
        completed: 0,
        total: 0,
        message: "Quellen werden gelesen …",
        chapterCount: 0,
        durationMs: 0,
        sha256: "",
        ...overrides,
    };
}

describe("production card", () => {
    it("offers resume and discard directly for an interrupted production", async () => {
        const api = installBridge({
            ...state,
            jobs: [job({ status: "interrupted" })],
        });
        render(<App />);
        await screen.findByText("Unterbrochen");
        fireEvent.click(
            screen.getByRole("button", { name: /Produktion fortsetzen/ }),
        );
        await waitFor(() =>
            expect(api.resume_build).toHaveBeenCalledWith("a".repeat(32)),
        );
        fireEvent.click(
            screen.getByRole("button", { name: /Verwerfen \/ neu starten/ }),
        );
        await waitFor(() =>
            expect(
                (
                    screen.getByLabelText(
                        "Microsoft-Learn-URL",
                    ) as HTMLInputElement
                ).value,
            ).toBe("https://learn.microsoft.com/de-de/training/x/"),
        );
        expect(api.discard_build).toHaveBeenCalledWith("a".repeat(32));
    });

    it("shows activity, elapsed time and a stall hint while running", async () => {
        const started = new Date(Date.now() - 125_000).toISOString();
        installBridge({
            ...state,
            jobs: [job({ startedAt: started, updatedAt: started })],
        });
        const { container } = render(<App />);
        await screen.findByText("Läuft");
        expect(screen.getByText(/läuft seit 2:0\d/)).toBeTruthy();
        expect(screen.getByText(/Arbeitet noch/)).toBeTruthy();
        expect(container.querySelector(".stages .active")).not.toBeNull();
        expect(container.querySelector(".bar.running")).not.toBeNull();
        expect(screen.queryByRole("button", { name: /fortsetzen/ })).toBeNull();
    });

    it("names the course and the chapter currently being produced", async () => {
        const long = "Beschreiben von Cloud-Computing ".repeat(4).trim();
        installBridge({
            ...state,
            jobs: [
                job({
                    stage: "media",
                    completed: 0,
                    total: 8,
                    courseTitle: "Grundlagen von Azure",
                    currentTitle: long,
                }),
            ],
        });
        const { container } = render(<App />);
        await screen.findByText("Läuft");
        const course = container.querySelector(".course-title");
        expect(course?.textContent).toBe("Grundlagen von Azure");
        expect(course?.getAttribute("title")).toBe("Grundlagen von Azure");
        const current = screen.getByTitle(long);
        expect(current.textContent).toContain("Kapitel 1 von 8");
        expect(current.textContent).toContain(long);
    });
});

describe("background production and phone delivery", () => {
    it("keeps producing while switching views and shows a sidebar indicator", async () => {
        const api = installBridge({
            ...state,
            jobs: [
                job({
                    progress: 42,
                    stage: "media",
                    examCode: "GH-200",
                    courseTitle: "GitHub Actions",
                }),
            ],
        });
        render(<App />);
        await screen.findByText("Produktion läuft · 42%");
        for (const name of [
            /Bibliothek/,
            /Handy koppeln/,
            /Einstellungen/,
            /Kurs erstellen/,
        ]) {
            fireEvent.click(screen.getByRole("button", { name }));
            expect(screen.getByText("Produktion läuft · 42%")).toBeTruthy();
        }
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        fireEvent.click(
            screen.getByRole("button", { name: /Produktion läuft/ }),
        );
        expect(
            (await screen.findAllByText("GH-200 · GitHub Actions")).length,
        ).toBeGreaterThan(1);
        expect(api.cancel_build).not.toHaveBeenCalled();
    });

    it("sends a finished course directly and renames it without producing again", async () => {
        const api = installBridge({
            ...state,
            pairing: { active: false, phonePaired: true },
            jobs: [
                job({
                    status: "completed",
                    stage: "completed",
                    progress: 100,
                    title: "GitHub Actions",
                    examCode: "GH-200",
                    officialTitle: "GitHub Actions Zertifizierung",
                    chapterCount: 2,
                    delivery: { state: "transferring", progress: 37 },
                }),
            ],
        });
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        expect(screen.getByText("GH-200 · GitHub Actions")).toBeTruthy();
        expect(screen.getByText("Wird übertragen … 37 %")).toBeTruthy();
        fireEvent.click(screen.getByRole("button", { name: "Umbenennen" }));
        fireEvent.change(screen.getByLabelText("Kurstitel"), {
            target: { value: "Actions" },
        });
        fireEvent.change(screen.getByLabelText("Prüfungscode"), {
            target: { value: "gh-201" },
        });
        fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
        await waitFor(() =>
            expect(api.rename_course).toHaveBeenCalledWith(
                "a".repeat(32),
                "Actions",
                "GH-201",
                null,
            ),
        );
        expect(api.start_build).not.toHaveBeenCalled();
        expect(
            screen.queryByRole("button", { name: /Handy koppeln →/ }),
        ).toBeNull();
    });

    it("sends with one click and shows the QR inline only when no phone is paired", async () => {
        const done = job({
            status: "completed",
            stage: "completed",
            progress: 100,
            title: "Cloud",
        });
        const api = installBridge({
            ...state,
            pairing: {
                active: true,
                qr: "data:image/png;base64,AA==",
                address: "192.168.178.162:8765",
            },
            jobs: [{ ...done, delivery: { state: "waiting" } }],
        });
        render(<App />);
        await screen.findByRole("region", { name: "Handy koppeln" });
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        expect(
            screen.getByText(
                /Erst koppeln: QR-Code mit der LearnOnTheRoad-App scannen/,
            ),
        ).toBeTruthy();
        fireEvent.click(
            screen.getByRole("button", { name: /An Handy senden/ }),
        );
        await waitFor(() =>
            expect(api.send_to_phone).toHaveBeenCalledWith("a".repeat(32)),
        );
        expect(
            screen.getByRole("region", { name: "Handy koppeln" }),
        ).toBeTruthy();
    });
});

describe("authoring notes and original URL", () => {
    it("passes authoring notes to the build and counts characters", async () => {
        const api = installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.change(screen.getByLabelText("Microsoft-Learn-URL"), {
            target: { value: "https://learn.microsoft.com/de-de/training/" },
        });
        const notes = screen.getByLabelText(
            "Hinweise zur Erstellung (optional)",
        ) as HTMLTextAreaElement;
        expect(notes.maxLength).toBe(2000);
        fireEvent.change(notes, { target: { value: "  Mehr Beispiele  " } });
        const parallelism = screen.getByLabelText(
            "Parallele Kapitel",
        ) as HTMLSelectElement;
        expect(
            Array.from(parallelism.options, (option) => option.value),
        ).toEqual(["2", "3", "4", "5"]);
        expect(parallelism.value).toBe("2");
        fireEvent.change(parallelism, { target: { value: "5" } });
        expect(screen.getByText("18 / 2000")).toBeTruthy();
        fireEvent.click(
            screen.getByRole("button", { name: /Hörkurs erstellen/ }),
        );
        await waitFor(() =>
            expect(api.start_build).toHaveBeenCalledWith(
                "https://learn.microsoft.com/de-de/training/",
                "de",
                null,
                null,
                "Mehr Beispiele",
                5,
                "male",
            ),
        );
    });

    it("opens the original and corrects it only with a valid https URL", async () => {
        const api = installBridge({
            ...state,
            jobs: [
                job({
                    status: "completed",
                    stage: "completed",
                    progress: 100,
                    title: "GitHub Actions",
                    url: "https://learn.microsoft.com/de-de/training/x/",
                    instructions: "Mehr Beispiele",
                }),
            ],
        });
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        expect(screen.getByText("Mehr Beispiele")).toBeTruthy();
        fireEvent.click(
            screen.getByRole("button", { name: /Original öffnen/ }),
        );
        await waitFor(() =>
            expect(api.open_source).toHaveBeenCalledWith("a".repeat(32)),
        );
        fireEvent.click(screen.getByRole("button", { name: "Umbenennen" }));
        const address = screen.getByLabelText("Original-Adresse");
        for (const bad of ["ftp://example.com", "http://example.com/"]) {
            fireEvent.change(address, { target: { value: bad } });
            expect(
                (
                    screen.getByRole("button", {
                        name: "Speichern",
                    }) as HTMLButtonElement
                ).disabled,
            ).toBe(true);
        }
        expect(
            (
                screen.getByRole("button", {
                    name: "Speichern",
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(true);
        fireEvent.change(address, {
            target: { value: "https://learn.microsoft.com/de-de/training/y/" },
        });
        fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
        await waitFor(() =>
            expect(api.rename_course).toHaveBeenCalledWith(
                "a".repeat(32),
                "GitHub Actions",
                "",
                "https://learn.microsoft.com/de-de/training/y/",
            ),
        );
    });
});

describe("production helpers", () => {
    it("shows media queue completion without inventing a current chapter", () => {
        const queued = job({
            stage: "media",
            completed: 2,
            total: 8,
            progressParams: {
                phase: "chapter",
                chapter: 0,
                phaseCompleted: 2,
                phaseTotal: 8,
                mediaCompleted: 2,
            },
        });
        expect(chapterCounter(queued)).toBe("2 von 8 Kapiteln fertig");
        render(
            <ProductionCard
                job={queued}
                now={Date.now()}
                busy={false}
                onCancel={vi.fn()}
                onResume={vi.fn()}
                onDiscard={vi.fn()}
            />,
        );
        expect(screen.getByText("Medienwarteschlange: 2 / 8")).toBeTruthy();
        expect(screen.queryByText("Kapitel 3 von 8")).toBeNull();
    });

    it("uses the actual out-of-order chapter and keeps overlapping drafting active", () => {
        const overlapping = job({
            stage: "media",
            completed: 1,
            total: 8,
            progressParams: {
                chapter: 5,
                draftsCompleted: 4,
                mediaCompleted: 1,
            },
        });
        expect(chapterCounter(overlapping)).toBe("Kapitel 5 von 8");
        expect(stageStatus(overlapping, "structure")).toBe("current");
        expect(stageStatus(overlapping, "media")).toBe("current");
        expect(
            stageStatus(
                {
                    ...overlapping,
                    progressParams: { draftsCompleted: 8, mediaCompleted: 1 },
                },
                "structure",
            ),
        ).toBe("done");
        expect(stageStatus(job({ stage: "media" }), "structure")).toBe("done");
        expect(
            chapterCounter({
                ...overlapping,
                status: "completed",
                completed: 8,
            }),
        ).toBe("8 von 8 Kapiteln fertig");
        expect(
            stageStatus(
                {
                    ...overlapping,
                    progressParams: { draftsCompleted: 0, mediaCompleted: 0 },
                },
                "structure",
            ),
        ).toBe("current");
    });

    it("renders localized phase counters and phase-only ETA, hiding unknown or inactive estimates", () => {
        setLanguage("en");
        const current = job({
            stage: "media",
            total: 8,
            currentTitle: "Chapter five",
            progressParams: {
                phase: "synthesis",
                chapter: 5,
                phaseCompleted: 3,
                phaseTotal: 12,
                elapsedMs: 65_000,
                etaSeconds: 90,
                draftsCompleted: 4,
                mediaCompleted: 1,
            },
        });
        const props = {
            now: Date.now(),
            busy: false,
            onCancel: vi.fn(),
            onResume: vi.fn(),
            onDiscard: vi.fn(),
        };
        try {
            const { rerender } = render(
                <ProductionCard {...props} job={current} />,
            );
            expect(
                screen.getByText("Speech synthesis: 3 / 12 segments"),
            ).toBeTruthy();
            expect(screen.getByText("Phase elapsed: 1:05")).toBeTruthy();
            expect(
                screen.getByText("Estimated phase remaining: 1:30"),
            ).toBeTruthy();
            expect(screen.getByText("Chapter 5 of 8")).toBeTruthy();
            rerender(
                <ProductionCard
                    {...props}
                    job={{
                        ...current,
                        progressParams: {
                            phase: "visuals",
                            phaseCompleted: 1,
                            phaseTotal: 2,
                            etaSeconds: -1,
                        },
                    }}
                />,
            );
            expect(screen.getByText("Visuals: 1 / 2 visuals")).toBeTruthy();
            expect(screen.queryByText(/Estimated phase remaining/)).toBeNull();
            rerender(
                <ProductionCard
                    {...props}
                    job={{ ...current, status: "failed" }}
                />,
            );
            expect(screen.queryByText(/Estimated phase remaining/)).toBeNull();
            rerender(
                <ProductionCard {...props} job={job({ stage: "media" })} />,
            );
            expect(screen.queryByText(/Phase elapsed/)).toBeNull();
        } finally {
            setLanguage("de");
        }
    });

    it("formats elapsed time and maps stage progress", () => {
        expect(formatElapsed(3_725_000)).toBe("1:02:05");
        expect(formatElapsed(65_000)).toBe("1:05");
        const media = job({ stage: "media" });
        expect(stageStatus(media, "crawl")).toBe("done");
        expect(stageStatus(media, "media")).toBe("current");
        expect(stageStatus(media, "completed")).toBe("pending");
        expect(productionState(job({ status: "cancelled" }))).toBe(
            "interrupted",
        );
        const now = Date.parse("2026-12-07T13:01:00Z");
        expect(isStalled(job({ updatedAt: "2026-12-07T13:00:30Z" }), now)).toBe(
            false,
        );
        expect(
            chapterCounter(job({ stage: "media", completed: 2, total: 8 })),
        ).toBe("Kapitel 3 von 8");
        expect(
            chapterCounter(
                job({
                    status: "interrupted",
                    stage: "media",
                    completed: 2,
                    total: 8,
                }),
            ),
        ).toBe("2 von 8 Kapiteln fertig");
        expect(chapterCounter(job({ total: 0 }))).toBeUndefined();
    });
});

describe("preview player", () => {
    it("keeps all 72 chapters hidden until requested and preserves the selected chapter when collapsed", async () => {
        const api = installBridge();
        const preview = await api.preview_course("a".repeat(32));
        vi.mocked(api.preview_course).mockResolvedValue({
            ...preview,
            chapters: Array.from({ length: 72 }, (_, index) => ({
                ...preview.chapters[0],
                id: `c${index + 1}`,
                title: `Kapitel ${index + 1}`,
            })),
        });
        render(<Player jobId={"a".repeat(32)} onClose={vi.fn()} />);
        const toggle = await screen.findByRole("button", {
            name: "Kapitel anzeigen (72)",
        });
        expect(toggle.getAttribute("aria-expanded")).toBe("false");
        expect(screen.queryByRole("button", { name: /Kapitel 72/ })).toBeNull();
        fireEvent.click(toggle);
        fireEvent.click(screen.getByRole("button", { name: /Kapitel 72/ }));
        await waitFor(() =>
            expect(api.preview_chapter).toHaveBeenLastCalledWith(
                "a".repeat(32),
                "c72",
            ),
        );
        fireEvent.click(toggle);
        expect(toggle.getAttribute("aria-expanded")).toBe("false");
        expect(screen.queryByRole("button", { name: /Kapitel 72/ })).toBeNull();
        expect(screen.getByText("Aktuell: Kapitel 72 von 72")).toBeTruthy();
        expect(screen.getByRole("button", { name: "Abspielen" })).toBeTruthy();
    });

    it("picks the active cue like the phone: half-open, latest start wins", () => {
        const cues = [
            { visualId: "a", startMs: 0, endMs: 5000 },
            { visualId: "b", startMs: 2000, endMs: 4000 },
        ];
        expect(activeCue(cues, 1000)?.visualId).toBe("a");
        expect(activeCue(cues, 3000)?.visualId).toBe("b");
        expect(activeCue(cues, 4000)?.visualId).toBe("a");
        expect(activeCue(cues, 5000)).toBeNull();
        const segments = [{ id: "s1", text: "x", startMs: 0, endMs: 1000 }];
        expect(activeSegment(segments, 999)).toBe("s1");
        expect(activeSegment(segments, 1000)).toBeNull();
        expect(clampSeek(-5, 100)).toBe(0);
        expect(clampSeek(500, 100)).toBe(100);
        expect(formatClock(65_000)).toBe("1:05");
    });

    it("plays a verified course from the library with chapters, visuals and transcript", async () => {
        const api = installBridge({
            ...state,
            jobs: [
                job({
                    status: "completed",
                    stage: "completed",
                    progress: 100,
                    title: "GitHub Actions",
                }),
            ],
        });
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        fireEvent.click(screen.getByRole("button", { name: /Anhören/ }));
        expect(await screen.findByText("GH-200 · GitHub Actions")).toBeTruthy();
        await waitFor(() =>
            expect(api.preview_chapter).toHaveBeenCalledWith(
                "a".repeat(32),
                "c1",
            ),
        );
        expect(await screen.findByAltText("Cover")).toBeTruthy();
        const audio = document.querySelector("audio") as HTMLAudioElement;
        audio.currentTime = 20;
        fireEvent.timeUpdate(audio);
        expect(await screen.findByAltText("Trigger")).toBeTruthy();
        expect(screen.getByText("0:20 / 1:00")).toBeTruthy();
        fireEvent.click(screen.getByLabelText(/Text einblenden/));
        expect(screen.getByText("Erster Satz").className).toBe("active");
        fireEvent.change(screen.getByRole("combobox"), {
            target: { value: "1.5" },
        });
        expect(audio.playbackRate).toBe(1.5);
        const chaptersToggle = screen.getByRole("button", {
            name: "Kapitel anzeigen (2)",
        });
        expect(chaptersToggle.getAttribute("aria-expanded")).toBe("false");
        expect(screen.getByText("Aktuell: Kapitel 1 von 2")).toBeTruthy();
        expect(screen.queryByRole("button", { name: /Workflows/ })).toBeNull();
        fireEvent.click(chaptersToggle);
        expect(chaptersToggle.getAttribute("aria-expanded")).toBe("true");
        fireEvent.click(screen.getByRole("button", { name: /Workflows/ }));
        await waitFor(() =>
            expect(api.preview_chapter).toHaveBeenCalledWith(
                "a".repeat(32),
                "c2",
            ),
        );
        expect(
            screen
                .getByRole("button", { name: /Workflows/ })
                .getAttribute("aria-current"),
        ).toBe("true");
        fireEvent.click(
            screen.getByRole("button", { name: "Kapitel ausblenden (2)" }),
        );
        expect(screen.queryByRole("button", { name: /Workflows/ })).toBeNull();
        expect(
            document.getElementById(
                chaptersToggle.getAttribute("aria-controls")!,
            )?.hidden,
        ).toBe(true);
        expect(screen.getByText("Aktuell: Kapitel 2 von 2")).toBeTruthy();
        expect(screen.getByRole("button", { name: "Abspielen" })).toBeTruthy();
        fireEvent.click(chaptersToggle);
        expect(
            screen
                .getByRole("button", { name: /Workflows/ })
                .getAttribute("aria-current"),
        ).toBe("true");
        fireEvent.click(screen.getByRole("button", { name: /Schließen/ }));
        expect(screen.getByRole("button", { name: /Anhören/ })).toBeTruthy();
    });

    it("shows a verification error instead of playing", async () => {
        const api = installBridge({
            ...state,
            jobs: [
                job({ status: "completed", stage: "completed", progress: 100 }),
            ],
        });
        vi.mocked(api.preview_course).mockRejectedValue(
            new Error("Signatur ungültig"),
        );
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        fireEvent.click(screen.getByRole("button", { name: /Anhören/ }));
        expect((await screen.findByRole("alert")).textContent).toContain(
            "Signatur ungültig",
        );
        expect(document.querySelector("audio")).toBeNull();
    });
});

describe("delete", () => {
    it("asks with title and exam code before deleting a library course", async () => {
        const api = installBridge({
            ...state,
            jobs: [
                job({
                    status: "completed",
                    stage: "completed",
                    progress: 100,
                    title: "GitHub Actions",
                    examCode: "GH-200",
                }),
            ],
        });
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        fireEvent.click(screen.getByRole("button", { name: "Löschen" }));
        const dialog = screen.getByRole("alertdialog");
        expect(dialog.textContent).toContain(
            "„GH-200 · GitHub Actions“ löschen?",
        );
        expect(dialog.textContent).toContain("Handy");
        fireEvent.click(screen.getByRole("button", { name: "Abbrechen" }));
        expect(screen.queryByRole("alertdialog")).toBeNull();
        expect(api.delete_course).not.toHaveBeenCalled();
        fireEvent.click(screen.getByRole("button", { name: "Löschen" }));
        fireEvent.click(
            screen.getByRole("button", { name: "Endgültig löschen" }),
        );
        await waitFor(() =>
            expect(api.delete_course).toHaveBeenCalledWith(
                "a".repeat(32),
                false,
            ),
        );
        await waitFor(() =>
            expect(screen.queryByRole("alertdialog")).toBeNull(),
        );
    });

    it("warns that a running production is stopped and deletes failed drafts", async () => {
        const api = installBridge({
            ...state,
            jobs: [
                job({
                    status: "running",
                    stage: "crawl",
                    progress: 1,
                    courseTitle: "Azure",
                }),
                job({
                    id: "f".repeat(32),
                    status: "failed",
                    title: "Alt",
                    url: "https://learn.microsoft.com/x",
                }),
            ],
        });
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: "Löschen" }));
        expect(screen.getByRole("alertdialog").textContent).toContain(
            "wird dabei beendet",
        );
        fireEvent.click(
            screen.getByRole("button", { name: "Anhalten und löschen" }),
        );
        await waitFor(() =>
            expect(api.delete_course).toHaveBeenCalledWith(
                "a".repeat(32),
                true,
            ),
        );
        fireEvent.click(screen.getByRole("button", { name: /Bibliothek/ }));
        fireEvent.click(screen.getByRole("button", { name: "Löschen" }));
        fireEvent.click(
            screen.getByRole("button", { name: "Endgültig löschen" }),
        );
        await waitFor(() =>
            expect(api.delete_course).toHaveBeenCalledWith(
                "f".repeat(32),
                false,
            ),
        );
    });
});

describe("languages", () => {
    it("keeps German and English catalogs in sync, including placeholders", () => {
        const placeholders = (text: string) =>
            [...text.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort();
        expect(Object.keys(catalogs.en).sort()).toEqual(
            Object.keys(catalogs.de).sort(),
        );
        for (const key of Object.keys(catalogs.de) as MessageKey[]) {
            expect(catalogs.en[key].trim(), key).not.toBe("");
            expect(placeholders(catalogs.en[key]), key).toEqual(
                placeholders(catalogs.de[key]),
            );
        }
    });

    it("renders in English and switches the language from settings", async () => {
        const api = installBridge({
            ...state,
            ui: { setting: "en", language: "en", system: "de" },
        });
        try {
            render(<App />);
            await screen.findByText("Studio connected");
            expect(document.documentElement.lang).toBe("en");
            expect(screen.getByLabelText("Audio course language")).toBeTruthy();
            fireEvent.click(screen.getByRole("button", { name: /Settings/ }));
            const select = screen.getByLabelText("Display language");
            expect(
                screen.getByRole("option", {
                    name: "Windows language (Deutsch)",
                }),
            ).toBeTruthy();
            fireEvent.change(select, { target: { value: "de" } });
            await waitFor(() =>
                expect(api.set_ui_language).toHaveBeenCalledWith("de"),
            );
        } finally {
            setLanguage("de");
        }
    });

    it("formats chapter counters in the active language", () => {
        const job = {
            status: "running",
            stage: "media",
            completed: 0,
            total: 8,
        } as Job;
        try {
            setLanguage("en");
            expect(chapterCounter(job)).toBe("Chapter 1 of 8");
        } finally {
            setLanguage("de");
        }
        expect(chapterCounter(job)).toBe("Kapitel 1 von 8");
    });
});

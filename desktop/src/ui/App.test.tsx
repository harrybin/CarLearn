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
import type { DesktopApi, Job, Snapshot } from "./bridge";
import {
    chapterCounter,
    formatElapsed,
    isStalled,
    productionState,
    stageStatus,
} from "./production";

const state: Snapshot = {
    jobs: [],
    logs: [],
    pairing: { active: false },
    libraryPath: "test-library",
};

function installBridge(snapshot = state) {
    const api: DesktopApi = {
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
    };
    window.pywebview = { api };
    return api;
}

afterEach(() => {
    cleanup();
    delete window.pywebview;
});

describe("desktop actions", () => {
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
        fireEvent.click(
            screen.getByRole("button", { name: /Hörkurs erstellen/ }),
        );
        await waitFor(() =>
            expect(api.start_build).toHaveBeenCalledWith(
                "https://learn.microsoft.com/en-us/training/",
                "en",
            ),
        );
    });

    it("clears token input after sending it and never renders it as text", async () => {
        const api = installBridge();
        render(<App />);
        await screen.findByText("Studio verbunden");
        fireEvent.click(screen.getByRole("button", { name: /Copilot & Logs/ }));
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
        render(<App />);
        expect(
            (await screen.findByText("Grundlagen von Azure")).getAttribute(
                "title",
            ),
        ).toBe("Grundlagen von Azure");
        const current = screen.getByTitle(long);
        expect(current.textContent).toContain("Kapitel 1 von 8");
        expect(current.textContent).toContain(long);
    });
});

describe("production helpers", () => {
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

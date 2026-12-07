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
import type { DesktopApi, Snapshot } from "./bridge";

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

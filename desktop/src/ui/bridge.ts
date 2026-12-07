export type Job = {
    id: string;
    url: string;
    language: string;
    created: string;
    title: string;
    status:
        | "running"
        | "cancelling"
        | "completed"
        | "failed"
        | "cancelled"
        | "interrupted";
    progress: number;
    stage: string;
    completed: number;
    total: number;
    message: string;
    chapterCount: number;
    durationMs: number;
    sha256: string;
    startedAt?: string;
    updatedAt?: string;
    resumed?: boolean;
    courseTitle?: string;
    currentTitle?: string;
};

export type Snapshot = {
    jobs: Job[];
    logs: string[];
    libraryPath: string;
    pairing: {
        active: boolean;
        address?: string;
        qr?: string;
        paired?: boolean;
    };
};

export type AuthStatus = { authenticated: boolean; storedToken: boolean };

export type HostCandidate = {
    address: string;
    adapter: string;
    kind: "wlan" | "ethernet" | "other" | "virtual";
    gateway: boolean;
    label: string;
};

export interface DesktopApi {
    get_snapshot(): Promise<Snapshot>;
    start_build(url: string, language: string): Promise<Job>;
    cancel_build(id: string): Promise<void>;
    resume_build(id: string): Promise<Job>;
    discard_build(id: string): Promise<{ url: string; language: string }>;
    save_token(token: string): Promise<void>;
    delete_token(): Promise<void>;
    auth_status(): Promise<AuthStatus>;
    login(): Promise<void>;
    network_hosts(): Promise<HostCandidate[]>;
    start_pairing(host: string): Promise<void>;
    stop_pairing(): Promise<void>;
    open_library(): Promise<void>;
}

declare global {
    interface Window {
        pywebview?: { api: DesktopApi };
    }
}

export function desktopApi(): DesktopApi {
    if (!window.pywebview?.api) {
        throw new Error(
            "Desktop-Verbindung fehlt. Bitte CarLearn Studio als Windows-App starten.",
        );
    }
    return window.pywebview.api;
}

export const isActive = (job: Job) =>
    job.status === "running" || job.status === "cancelling";

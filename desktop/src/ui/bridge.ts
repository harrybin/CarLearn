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
    examCode?: string;
    officialTitle?: string;
    delivery?: Delivery;
};

export type Delivery = {
    state: "waiting" | "transferring" | "sent" | "received" | "outdated";
    progress?: number;
};

export type CourseIdentity = { examCode: string; officialTitle: string };

export type Snapshot = {
    jobs: Job[];
    logs: string[];
    libraryPath: string;
    pairing: {
        active: boolean;
        address?: string;
        qr?: string;
        paired?: boolean;
        phonePaired?: boolean;
        phoneSeen?: string;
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
    start_build(
        url: string,
        language: string,
        title: string | null,
        examCode: string | null,
    ): Promise<Job>;
    detect_course(url: string, language: string): Promise<CourseIdentity>;
    rename_course(id: string, title: string, examCode: string): Promise<Job>;
    send_to_phone(id: string): Promise<{ phonePaired: boolean }>;
    forget_phone(): Promise<void>;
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

export const EXAM_CODE = /^[A-Z]{2,5}-\d{2,4}$/;

/** Display rule shared with the phone: "GH-200 · GitHub Actions", or only the title. */
export function courseLabel(examCode: string | undefined, title: string) {
    return examCode ? `${examCode} · ${title}` : title;
}

export function deliveryText(
    delivery: Delivery | undefined,
    phonePaired: boolean,
): string {
    switch (delivery?.state) {
        case "waiting":
            return phonePaired
                ? "Wartet aufs Handy – CarLearn auf dem Handy öffnen (gleiches WLAN)."
                : "Erst koppeln: QR-Code mit der CarLearn-App scannen.";
        case "transferring":
            return `Wird übertragen … ${delivery.progress ?? 0} %`;
        case "sent":
            return "Übertragen – das Handy importiert den Kurs.";
        case "received":
            return "Auf dem Handy ✓";
        case "outdated":
            return "Umbenannt – erneut senden, damit das Handy den neuen Titel bekommt.";
        default:
            return "";
    }
}

import type { ChapterMedia, PreviewCourse } from "./playback";
import { t, type LanguageSetting } from "./i18n";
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
    instructions?: string;
    chapterParallelism?: number;
    voice?: Voice;
    progressParams?: {
        phase?: string;
        phaseCompleted?: number;
        phaseTotal?: number;
        chapter?: number;
        elapsedMs?: number;
        etaSeconds?: number;
        draftsCompleted?: number;
        mediaCompleted?: number;
    };
    delivery?: Delivery;
};

export type Delivery = {
    state: "waiting" | "transferring" | "sent" | "received" | "outdated";
    progress?: number;
};

export type CourseIdentity = { examCode: string; officialTitle: string };

export type UpdateStatus = {
    state:
        | "idle"
        | "checking"
        | "available"
        | "current"
        | "downloading"
        | "verifying"
        | "staging"
        | "ready"
        | "restarting"
        | "installed"
        | "error";
    current: string;
    supported: boolean;
    available?: string;
    progress?: number;
    message?: string;
};

export type Snapshot = {
    update?: UpdateStatus;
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
    ui?: {
        setting: LanguageSetting;
        language: "de" | "en";
        system: "de" | "en";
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
    check_update(): Promise<void>;
    download_update(): Promise<void>;
    install_update(): Promise<void>;
    get_snapshot(): Promise<Snapshot>;
    start_build(
        url: string,
        language: string,
        title: string | null,
        examCode: string | null,
        instructions: string | null,
        chapterParallelism: number,
        voice: Voice,
    ): Promise<Job>;
    detect_course(url: string, language: string): Promise<CourseIdentity>;
    rename_course(
        id: string,
        title: string,
        examCode: string,
        sourceUrl: string | null,
    ): Promise<Job>;
    open_source(id: string): Promise<string>;
    preview_course(id: string): Promise<PreviewCourse>;
    preview_chapter(id: string, chapterId: string): Promise<ChapterMedia>;
    send_to_phone(id: string): Promise<{ phonePaired: boolean }>;
    forget_phone(): Promise<void>;
    cancel_build(id: string): Promise<void>;
    resume_build(id: string): Promise<Job>;
    delete_course(id: string, stopRunning: boolean): Promise<void>;
    discard_build(
        id: string,
    ): Promise<{ url: string; language: string; voice?: Voice | "" }>;
    save_token(token: string): Promise<void>;
    delete_token(): Promise<void>;
    auth_status(): Promise<AuthStatus>;
    login(): Promise<void>;
    network_hosts(): Promise<HostCandidate[]>;
    start_pairing(host: string): Promise<void>;
    stop_pairing(): Promise<void>;
    open_library(): Promise<void>;
    set_ui_language(setting: LanguageSetting): Promise<void>;
}

declare global {
    interface Window {
        pywebview?: { api: DesktopApi };
    }
}

/** pywebview creates an empty `api` object before it adds the methods and fires `pywebviewready`. */
export function bridgeReady(): boolean {
    return typeof window.pywebview?.api?.get_snapshot === "function";
}

export function desktopApi(): DesktopApi {
    if (!bridgeReady()) {
        throw new Error(t("bridge.missing"));
    }
    return window.pywebview!.api;
}

export const isActive = (job: Job) =>
    job.status === "running" || job.status === "cancelling";

export const EXAM_CODE = /^[A-Z]{2,5}-\d{2,4}$/;

export const MAX_INSTRUCTIONS = 2000;

export type Voice = "female" | "male";

/** Mirrors Studio's catalog: the first voice per language is its original default. */
export const VOICES: Record<string, { gender: Voice; name: string }[]> = {
    de: [
        { gender: "male", name: "Thorsten" },
        { gender: "female", name: "Kerstin" },
    ],
    en: [
        { gender: "female", name: "Lessac" },
        { gender: "male", name: "Norman" },
    ],
};

export function defaultVoice(language: string): Voice {
    return (VOICES[language] ?? VOICES.de)[0].gender;
}

export function voiceLabel(language: string, voice: Voice): string {
    const name = (VOICES[language] ?? VOICES.de).find(
        (option) => option.gender === voice,
    )?.name;
    return t("voice.option", { gender: t(`voice.${voice}`), name: name ?? "" });
}

/** Mirrors the backend and Android rule: only https URLs with a host, no whitespace, quotes or angle brackets. */
export function isHttpsUrl(value: string): boolean {
    if (value.length > 2048 || /[\s"'<>\\`]/.test(value)) return false;
    try {
        const url = new URL(value);
        return url.protocol === "https:" && url.hostname !== "";
    } catch {
        return false;
    }
}

/** "learn.microsoft.com/de-de/training/…" for compact display. */
/** An empty field keeps the stored URL; anything else must be https. */
export function urlOk(value: string): boolean {
    return value.trim() === "" || isHttpsUrl(value.trim());
}

export function changedUrl(edited: string, original?: string): string | null {
    const value = edited.trim();
    return value && value !== (original ?? "") ? value : null;
}

export function shortUrl(value: string): string {
    try {
        const url = new URL(value);
        const text = url.hostname + url.pathname.replace(/\/$/, "");
        return text.length > 60 ? `${text.slice(0, 59)}…` : text;
    } catch {
        return value;
    }
}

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
                ? t("delivery.waitingPaired")
                : t("delivery.waitingUnpaired");
        case "transferring":
            return t("delivery.transferring", {
                progress: delivery.progress ?? 0,
            });
        case "sent":
            return t("delivery.sent");
        case "received":
            return t("delivery.received");
        case "outdated":
            return t("delivery.outdated");
        default:
            return "";
    }
}

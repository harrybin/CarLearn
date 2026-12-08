import { useState } from "react";
import { desktopApi, type UpdateStatus } from "./bridge";
import { t } from "./i18n";

export function UpdateCard({
    update,
    active,
    busy,
    act,
}: {
    update: UpdateStatus;
    active: boolean;
    busy: boolean;
    act: (action: () => Promise<void>) => Promise<void>;
}) {
    const [confirming, setConfirming] = useState(false);
    const working = [
        "checking",
        "downloading",
        "verifying",
        "staging",
        "restarting",
    ].includes(update.state);
    return (
        <section className="card">
            <h2>{t("update.title")}</h2>
            <p>{t("update.currentVersion", { version: update.current })}</p>
            {update.available ? (
                <p>{t("update.available", { version: update.available })}</p>
            ) : null}
            <p role="status" aria-live="polite">
                {t(`update.${update.state}`, {
                    version: update.available ?? update.current,
                })}
            </p>
            {update.state === "downloading" ? (
                <progress max={100} value={update.progress ?? 0} />
            ) : null}
            {update.message ? <p role="alert">{update.message}</p> : null}
            {!update.supported ? (
                <p className="hint">{t("update.source")}</p>
            ) : null}
            {active ? <p className="hint">{t("update.active")}</p> : null}
            <div className="actions">
                <button
                    className="secondary"
                    disabled={busy || working || update.state === "ready"}
                    onClick={() => void act(() => desktopApi().check_update())}
                >
                    {t("update.check")}
                </button>
                {update.state === "available" && update.supported ? (
                    <button
                        disabled={busy}
                        onClick={() =>
                            void act(() => desktopApi().download_update())
                        }
                    >
                        {t("update.download")}
                    </button>
                ) : null}
                {update.state === "ready" ? (
                    <button
                        disabled={busy || active}
                        onClick={() => setConfirming(true)}
                    >
                        {t("update.install")}
                    </button>
                ) : null}
            </div>
            {confirming ? (
                <div
                    role="dialog"
                    aria-modal="true"
                    aria-label={t("update.install")}
                >
                    <p>{t("update.confirm")}</p>
                    <div className="actions">
                        <button
                            disabled={busy || active}
                            onClick={() => {
                                setConfirming(false);
                                void act(() => desktopApi().install_update());
                            }}
                        >
                            {t("update.install")}
                        </button>
                        <button
                            className="secondary"
                            onClick={() => setConfirming(false)}
                        >
                            {t("update.cancel")}
                        </button>
                    </div>
                </div>
            ) : null}
        </section>
    );
}

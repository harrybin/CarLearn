import { useEffect, useId, useRef, useState } from "react";
import { courseLabel, desktopApi } from "./bridge";
import {
    activeCue,
    activeSegment,
    clampSeek,
    formatClock,
    SKIP_MS,
    SPEEDS,
    type ChapterMedia,
    type PreviewCourse,
} from "./playback";
import { locale, t } from "./i18n";

function message(reason: unknown): string {
    return reason instanceof Error ? reason.message : String(reason);
}

export function Player({
    jobId,
    onClose,
}: {
    jobId: string;
    onClose: () => void;
}) {
    const audio = useRef<HTMLAudioElement>(null);
    const [course, setCourse] = useState<PreviewCourse | null>(null);
    const [chapterId, setChapterId] = useState("");
    const [media, setMedia] = useState<ChapterMedia | null>(null);
    const [error, setError] = useState("");
    const [positionMs, setPositionMs] = useState(0);
    const [playing, setPlaying] = useState(false);
    const [speed, setSpeed] = useState(1);
    const [transcript, setTranscript] = useState(false);
    const [chaptersExpanded, setChaptersExpanded] = useState(false);
    const chaptersId = useId();

    useEffect(() => {
        let stopped = false;
        desktopApi()
            .preview_course(jobId)
            .then((loaded) => {
                if (stopped) return;
                setCourse(loaded);
                setChapterId(loaded.chapters[0]?.id ?? "");
            })
            .catch((reason: unknown) => !stopped && setError(message(reason)));
        return () => {
            stopped = true;
        };
    }, [jobId]);

    useEffect(() => {
        if (!chapterId) return;
        let stopped = false;
        desktopApi()
            .preview_chapter(jobId, chapterId)
            .then((loaded) => !stopped && setMedia(loaded))
            .catch((reason: unknown) => !stopped && setError(message(reason)));
        return () => {
            stopped = true;
        };
    }, [jobId, chapterId]);

    useEffect(() => {
        if (audio.current) audio.current.playbackRate = speed;
    }, [speed, media]);

    function selectChapter(id: string) {
        if (id === chapterId) return;
        setMedia(null);
        setPositionMs(0);
        setPlaying(false);
        setChapterId(id);
    }

    const chapter = course?.chapters.find((item) => item.id === chapterId);
    const durationMs = chapter?.durationMs ?? 0;
    const cue = media ? activeCue(media.cues, positionMs) : null;
    const visual = cue && media ? media.visuals[cue.visualId] : undefined;
    const segmentId = chapter
        ? activeSegment(chapter.segments, positionMs)
        : null;
    const chapterIndex =
        course?.chapters.findIndex((item) => item.id === chapterId) ?? -1;

    function seek(ms: number) {
        const target = clampSeek(ms, durationMs);
        if (audio.current) audio.current.currentTime = target / 1000;
        setPositionMs(target);
    }

    function toggle() {
        const element = audio.current;
        if (!element) return;
        if (element.paused) {
            element
                .play()
                .catch((reason: unknown) => setError(message(reason)));
        } else {
            element.pause();
        }
    }

    return (
        <section className="card player" aria-label={t("player.label")}>
            <header className="player-head">
                <div>
                    <p className="eyebrow">{t("player.eyebrow")}</p>
                    <h2>
                        {course
                            ? courseLabel(course.examCode, course.title)
                            : t("player.checking")}
                    </h2>
                </div>
                <button type="button" className="secondary" onClick={onClose}>
                    {t("player.close")}
                </button>
            </header>
            {error ? (
                <p className="error" role="alert">
                    {error}
                </p>
            ) : null}
            {course ? (
                <div className="player-body">
                    <nav
                        className="chapter-navigation"
                        aria-label={t("player.chapters")}
                    >
                        <button
                            type="button"
                            className="secondary chapter-toggle"
                            aria-expanded={chaptersExpanded}
                            aria-controls={chaptersId}
                            onClick={() =>
                                setChaptersExpanded((expanded) => !expanded)
                            }
                        >
                            {t(
                                chaptersExpanded
                                    ? "player.hideChapters"
                                    : "player.showChapters",
                                {
                                    count: course.chapters.length,
                                },
                            )}
                            <span aria-hidden="true">
                                {chaptersExpanded ? "▴" : "▾"}
                            </span>
                        </button>
                        {!chaptersExpanded && chapter ? (
                            <p className="hint">
                                <span>
                                    {t("player.currentChapter", {
                                        number: chapterIndex + 1,
                                        count: course.chapters.length,
                                    })}
                                </span>
                                <br />
                                {chapter.title}
                            </p>
                        ) : null}
                        <ol
                            id={chaptersId}
                            className="chapters"
                            aria-label={t("player.chapters")}
                            hidden={!chaptersExpanded}
                        >
                            {course.chapters.map((item, index) => (
                                <li key={item.id}>
                                    <button
                                        type="button"
                                        className={
                                            item.id === chapterId
                                                ? "chapter active"
                                                : "chapter"
                                        }
                                        aria-current={
                                            item.id === chapterId
                                                ? "true"
                                                : undefined
                                        }
                                        title={item.title}
                                        onClick={() => selectChapter(item.id)}
                                    >
                                        <span>{index + 1}</span>
                                        {item.title}
                                        <small>
                                            {formatClock(item.durationMs)}
                                        </small>
                                    </button>
                                </li>
                            ))}
                        </ol>
                    </nav>
                    <div className="stage">
                        <figure className="visual">
                            {visual ? (
                                <img src={visual.image} alt={visual.title} />
                            ) : course.cover ? (
                                <img src={course.cover} alt="Cover" />
                            ) : (
                                <div className="visual-empty">▶</div>
                            )}
                            <figcaption>
                                {visual ? (
                                    <>
                                        <strong>{visual.title}</strong>{" "}
                                        {visual.caption}
                                    </>
                                ) : (
                                    chapter?.title
                                )}
                            </figcaption>
                        </figure>
                        {media ? (
                            <audio
                                ref={audio}
                                src={media.audio}
                                preload="auto"
                                onTimeUpdate={(event) =>
                                    setPositionMs(
                                        event.currentTarget.currentTime * 1000,
                                    )
                                }
                                onPlay={() => setPlaying(true)}
                                onPause={() => setPlaying(false)}
                                onEnded={() => {
                                    setPlaying(false);
                                    const next =
                                        course.chapters[chapterIndex + 1];
                                    if (next) selectChapter(next.id);
                                }}
                            />
                        ) : (
                            <p className="hint" role="status">
                                {t("player.loading")}
                            </p>
                        )}
                        <div className="transport">
                            <button
                                type="button"
                                className="secondary"
                                aria-label={t("player.back")}
                                disabled={!media}
                                onClick={() => seek(positionMs - SKIP_MS)}
                            >
                                ↺ 15
                            </button>
                            <button
                                type="button"
                                className="primary play"
                                aria-label={
                                    playing
                                        ? t("player.pause")
                                        : t("player.play")
                                }
                                disabled={!media}
                                onClick={toggle}
                            >
                                {playing ? "❚❚" : "▶"}
                            </button>
                            <button
                                type="button"
                                className="secondary"
                                aria-label={t("player.forward")}
                                disabled={!media}
                                onClick={() => seek(positionMs + SKIP_MS)}
                            >
                                15 ↻
                            </button>
                            <input
                                type="range"
                                aria-label={t("player.position")}
                                min={0}
                                max={durationMs}
                                step={1000}
                                value={Math.min(positionMs, durationMs)}
                                disabled={!media}
                                onChange={(event) =>
                                    seek(Number(event.target.value))
                                }
                            />
                            <span className="clock">
                                {formatClock(positionMs)} /{" "}
                                {formatClock(durationMs)}
                            </span>
                            <label className="speed">
                                {t("player.speed")}
                                <select
                                    value={speed}
                                    onChange={(event) =>
                                        setSpeed(Number(event.target.value))
                                    }
                                >
                                    {SPEEDS.map((value) => (
                                        <option key={value} value={value}>
                                            {value.toLocaleString(locale())}×
                                        </option>
                                    ))}
                                </select>
                            </label>
                        </div>
                        <label className="check">
                            <input
                                type="checkbox"
                                checked={transcript}
                                onChange={(event) =>
                                    setTranscript(event.target.checked)
                                }
                            />{" "}
                            {t("player.showText")}
                        </label>
                        {transcript && chapter ? (
                            <div
                                className="transcript"
                                aria-label={t("player.transcript")}
                            >
                                {chapter.segments.map((segment) => (
                                    <p
                                        key={segment.id}
                                        className={
                                            segment.id === segmentId
                                                ? "active"
                                                : undefined
                                        }
                                        onClick={() => seek(segment.startMs)}
                                    >
                                        {segment.text}
                                    </p>
                                ))}
                                {chapter.keyTakeaways.length > 0 ? (
                                    <ul>
                                        {chapter.keyTakeaways.map((item) => (
                                            <li key={item}>{item}</li>
                                        ))}
                                    </ul>
                                ) : null}
                            </div>
                        ) : null}
                    </div>
                </div>
            ) : null}
        </section>
    );
}

package de.harrybin.learnontheroad.core.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** Root of `manifest.json` inside a `.clpkg` package. See docs/package-format.md. */
@Serializable
data class CourseManifest(
    val formatVersion: Int,
    val id: String,
    val title: String,
    /** Optional official exam code such as `GH-200`; taken from the Learn page, never from the model. */
    val examCode: String? = null,
    /** Optional official title published by Microsoft Learn; `title` stays the user-editable name. */
    val officialTitle: String? = null,
    /** URL the user originally entered (unchanged, https only); opened from the phone via "Original öffnen". */
    val originalUrl: String? = null,
    /** Optional authoring notes the user gave when the course was produced. Display only. */
    val authoringNotes: String? = null,
    val subtitle: String = "",
    val language: String = "de-DE",
    val version: String,
    val source: Source,
    val cover: String? = null,
    val chapters: List<Chapter>,
    val visuals: List<Visual> = emptyList(),
    /** Relative path → lowercase hex SHA-256 for every payload file in the package. */
    val files: Map<String, String> = emptyMap(),
) {
    fun chapter(id: String): Chapter? = chapters.firstOrNull { it.id == id }

    fun visual(id: String): Visual? = visuals.firstOrNull { it.id == id }

    /** Title shown in the library, player and Android Auto, e.g. `GH-200 · GitHub Actions`. */
    val displayTitle: String
        get() = examCode?.let { "$it · $title" } ?: title

    /** Page to open from the phone: the user's original URL, else the canonical source page. */
    val openableUrl: String?
        get() = (originalUrl ?: source.url).takeIf { it.startsWith("https://") }
}

@Serializable
data class Source(
    val url: String,
    val title: String = "",
    val license: String = "",
    val attribution: String = "",
)

@Serializable
data class Chapter(
    val id: String,
    val title: String,
    val audio: String,
    val durationMs: Long,
    val segments: List<Segment> = emptyList(),
    val keyTakeaways: List<String> = emptyList(),
    val sourceUrl: String? = null,
)

@Serializable
data class Segment(
    val id: String,
    val text: String,
    val startMs: Long,
    val endMs: Long,
    val sourceUrl: String? = null,
)

@Serializable
enum class VisualKind {
    @SerialName("diagram")
    DIAGRAM,

    @SerialName("termCard")
    TERM_CARD,

    @SerialName("comparison")
    COMPARISON,

    @SerialName("image")
    IMAGE,

    @SerialName("takeaway")
    TAKEAWAY,
}

@Serializable
data class Visual(
    val id: String,
    val kind: VisualKind,
    val title: String,
    /** Full-detail image for the phone. */
    val image: String,
    /** High-contrast, max ~6 words image for Android Auto artwork (ADR 003). */
    val drivingImage: String,
    val caption: String = "",
    val segmentIds: List<String> = emptyList(),
    val sourceUrl: String? = null,
)

/** A time range of a chapter's audio during which [visualId] is shown. */
@Serializable
data class Cue(
    val visualId: String,
    val startMs: Long,
    val endMs: Long,
)

/** Root of `cues.json`: chapterId → cues. */
@Serializable
data class CueSheet(
    val chapters: Map<String, List<Cue>>,
) {
    fun forChapter(chapterId: String): List<Cue> = chapters[chapterId].orEmpty()
}

/** A fully parsed and validated package: manifest plus cue sheet. */
data class Course(
    val manifest: CourseManifest,
    val cues: CueSheet,
) {
    val id: String get() = manifest.id

    /**
     * Artwork shown before the first cue: the manifest cover, or — for packages without a cover —
     * the driving image of the chapter's first cue, then the first visual of the course.
     */
    fun coverArtwork(chapterId: String? = null): String? =
        manifest.cover
            ?: chapterId
                ?.let { cues.forChapter(it).minByOrNull(Cue::startMs) }
                ?.let { manifest.visual(it.visualId)?.drivingImage }
            ?: manifest.visuals.firstOrNull()?.drivingImage
}

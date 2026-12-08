package de.harrybin.learnontheroad.feature.player

import de.harrybin.learnontheroad.core.model.Course
import de.harrybin.learnontheroad.core.model.Segment
import de.harrybin.learnontheroad.core.model.Visual
import de.harrybin.learnontheroad.core.playback.CueEngine

/** A visual marker on the chapter timeline. */
data class TimelineMarker(
    val positionMs: Long,
    val visualId: String,
    val title: String,
)

/** What the phone player shows for a chapter at a given position (pure, unit-tested). */
data class ChapterSnapshot(
    val courseTitle: String,
    val chapterTitle: String,
    val chapterIndex: Int,
    val chapterCount: Int,
    val durationMs: Long,
    val visual: Visual?,
    val segment: Segment?,
    val markers: List<TimelineMarker>,
    val keyTakeaways: List<String>,
    val sourceAttribution: String,
)

/** Builds [ChapterSnapshot]s; caches one [CueEngine] per chapter. */
class ChapterSnapshotter {
    private val engines = mutableMapOf<String, CueEngine>()

    fun snapshot(
        course: Course,
        chapterId: String,
        positionMs: Long,
    ): ChapterSnapshot? {
        val chapterIndex = course.manifest.chapters.indexOfFirst { it.id == chapterId }
        if (chapterIndex < 0) return null
        val chapter = course.manifest.chapters[chapterIndex]
        val engine = engines.getOrPut("${course.id}/$chapterId/${course.manifest.version}") { CueEngine(course.cues.forChapter(chapterId)) }
        val visual = engine.activeAt(positionMs)?.let { course.manifest.visual(it.visualId) }
        val segment = chapter.segments.lastOrNull { positionMs >= it.startMs && positionMs < it.endMs }
        val markers =
            engine.cues
                .groupBy { it.startMs }
                .map { (start, cues) ->
                    // Same tie-break as CueEngine.activeAt: the last cue in sort order wins.
                    val visualId = cues.last().visualId
                    TimelineMarker(
                        start,
                        visualId,
                        course.manifest
                            .visual(visualId)
                            ?.title
                            .orEmpty(),
                    )
                }
        val source = course.manifest.source
        return ChapterSnapshot(
            courseTitle = course.manifest.displayTitle,
            chapterTitle = chapter.title,
            chapterIndex = chapterIndex,
            chapterCount = course.manifest.chapters.size,
            durationMs = chapter.durationMs,
            visual = visual,
            segment = segment,
            markers = markers,
            keyTakeaways = chapter.keyTakeaways,
            sourceAttribution = source.attribution.ifBlank { source.url },
        )
    }
}

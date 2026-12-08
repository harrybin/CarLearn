package de.harrybin.learnontheroad.feature.player

import de.harrybin.learnontheroad.core.model.Chapter
import de.harrybin.learnontheroad.core.model.Course
import de.harrybin.learnontheroad.core.model.CourseManifest
import de.harrybin.learnontheroad.core.model.Cue
import de.harrybin.learnontheroad.core.model.CueSheet
import de.harrybin.learnontheroad.core.model.Segment
import de.harrybin.learnontheroad.core.model.Source
import de.harrybin.learnontheroad.core.model.Visual
import de.harrybin.learnontheroad.core.model.VisualKind
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class ChapterSnapshotTest {
    private fun course(attribution: String = "Quelle: Microsoft Learn") =
        Course(
            CourseManifest(
                formatVersion = 1,
                id = "ab730",
                title = "AB-730",
                version = "1",
                source = Source("https://learn.microsoft.com/x", attribution = attribution),
                chapters =
                    listOf(
                        Chapter(
                            "c1",
                            "Grundlagen",
                            "chapters/c1.mp3",
                            10_000,
                            segments = listOf(Segment("s1", "Eins.", 0, 4_000), Segment("s2", "Zwei.", 4_000, 10_000)),
                            keyTakeaways = listOf("Merke"),
                        ),
                        Chapter("c2", "Prompts", "chapters/c2.mp3", 5_000),
                    ),
                visuals =
                    listOf(
                        Visual("v1", VisualKind.DIAGRAM, "Diagramm", "visuals/v1.png", "visuals/v1-drive.png"),
                        Visual("v2", VisualKind.TAKEAWAY, "Merksatz", "visuals/v2.png", "visuals/v2-drive.png"),
                    ),
            ),
            CueSheet(mapOf("c1" to listOf(Cue("v2", 4_000, 10_000), Cue("v1", 0, 4_000), Cue("v1", 4_000, 4_500)))),
        )

    private val snapshotter = ChapterSnapshotter()

    @Test
    fun `maps position to visual, segment and markers`() {
        val s = snapshotter.snapshot(course(), "c1", 4_500)!!
        assertEquals("v2", s.visual?.id)
        assertEquals("s2", s.segment?.id)
        assertEquals(listOf(0L, 4_000L), s.markers.map { it.positionMs })
        assertEquals("Merksatz", s.markers[1].title)
        assertEquals(0, s.chapterIndex)
        assertEquals(2, s.chapterCount)
        assertEquals(listOf("Merke"), s.keyTakeaways)
        assertEquals("Quelle: Microsoft Learn", s.sourceAttribution)
        assertEquals("v1", snapshotter.snapshot(course(), "c1", 2_000)!!.visual?.id)
    }

    @Test
    fun `chapter without cues has no visual and attribution falls back to url`() {
        val s = snapshotter.snapshot(course(attribution = ""), "c2", 1_000)!!
        assertNull(s.visual)
        assertNull(s.segment)
        assertEquals("https://learn.microsoft.com/x", s.sourceAttribution)
        assertNull(snapshotter.snapshot(course(), "nope", 0))
    }
}

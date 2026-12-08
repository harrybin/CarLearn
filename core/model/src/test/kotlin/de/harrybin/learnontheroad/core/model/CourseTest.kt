package de.harrybin.learnontheroad.core.model

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test

class CourseTest {
    private fun visual(id: String) = Visual(id, VisualKind.TAKEAWAY, id, "visuals/$id.png", "visuals/${id}_drive.png")

    private fun course(
        cover: String? = null,
        visuals: List<Visual> = listOf(visual("v1"), visual("v2"), visual("v3")),
        cues: Map<String, List<Cue>> = mapOf("c2" to listOf(Cue("v3", 5_000, 9_000), Cue("v2", 1_000, 5_000))),
    ) = Course(
        CourseManifest(
            formatVersion = 1,
            id = "ab730",
            title = "AB-730",
            version = "1",
            source = Source("https://learn.microsoft.com/x"),
            cover = cover,
            chapters = listOf(Chapter("c1", "Eins", "chapters/c1.mp3", 10_000), Chapter("c2", "Zwei", "chapters/c2.mp3", 10_000)),
            visuals = visuals,
        ),
        CueSheet(cues),
    )

    @Test
    fun `manifest cover wins`() {
        assertEquals("visuals/cover.png", course(cover = "visuals/cover.png").coverArtwork("c2"))
    }

    @Test
    fun `without cover the chapter's earliest cue visual is used`() {
        assertEquals("visuals/v2_drive.png", course().coverArtwork("c2"))
    }

    @Test
    fun `without chapter cues the first course visual is used`() {
        assertEquals("visuals/v1_drive.png", course().coverArtwork("c1"))
        assertEquals("visuals/v1_drive.png", course().coverArtwork())
    }

    @Test
    fun `no cover and no visuals yields no artwork`() {
        assertNull(course(visuals = emptyList(), cues = emptyMap()).coverArtwork("c1"))
    }
}

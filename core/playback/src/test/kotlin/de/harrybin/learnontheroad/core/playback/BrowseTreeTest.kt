package de.harrybin.learnontheroad.core.playback

import de.harrybin.learnontheroad.core.data.ListeningPosition
import de.harrybin.learnontheroad.core.data.ListeningState
import de.harrybin.learnontheroad.core.model.Chapter
import de.harrybin.learnontheroad.core.model.Course
import de.harrybin.learnontheroad.core.model.CourseManifest
import de.harrybin.learnontheroad.core.model.CueSheet
import de.harrybin.learnontheroad.core.model.Source
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class BrowseTreeTest {
    private fun course(
        id: String,
        title: String,
        vararg chapters: String,
    ) = Course(
        CourseManifest(
            formatVersion = 1,
            id = id,
            title = title,
            subtitle = "Sub $id",
            version = "1",
            source = Source("https://learn.microsoft.com/x"),
            cover = "visuals/cover.png",
            chapters = chapters.mapIndexed { i, t -> Chapter("c${i + 1}", t, "chapters/c${i + 1}.mp3", 1_000L * (i + 1)) },
        ),
        CueSheet(emptyMap()),
    )

    private val courses =
        listOf(
            course("ab730", "AB-730 Copilot", "Grundlagen generativer KI", "Prompts und Chats", "Agenten"),
            course("az900", "AZ-900", "Cloud Konzepte"),
        )

    @Test
    fun `root lists continue and courses`() {
        val tree = BrowseTree(courses)
        assertEquals(BrowseTree.ROOT, tree.root().id)
        assertEquals(listOf("continue", "courses"), tree.children("root")!!.map { it.id })
        assertEquals(listOf("course/ab730", "course/az900"), tree.children("courses")!!.map { it.id })
        assertTrue(tree.children("continue")!!.isEmpty())
        assertNull(tree.children("unknown"))
        assertNull(tree.children("course/missing"))
    }

    @Test
    fun `course children are playable chapters with metadata`() {
        val chapters = BrowseTree(courses).children("course/ab730")!!
        assertEquals(listOf("chapter/ab730/c1", "chapter/ab730/c2", "chapter/ab730/c3"), chapters.map { it.id })
        val first = chapters.first()
        assertTrue(first.playable)
        assertEquals("AB-730 Copilot", first.subtitle)
        assertEquals("visuals/cover.png", first.artworkPath)
        assertEquals(1_000L, first.durationMs)
    }

    @Test
    fun `continue shows last played chapter`() {
        val state =
            ListeningState(
                positions =
                    listOf(
                        ListeningPosition("ab730", "c1", 10, updatedAt = 1),
                        ListeningPosition("ab730", "c2", 20, updatedAt = 5),
                    ),
            )
        val node = BrowseTree(courses, state).children("continue")!!.single()
        assertEquals("chapter/ab730/c2", node.id)
        assertEquals("Weiterhören", node.subtitle)
        val stale = ListeningState(listOf(ListeningPosition("gone", "c1", 0, 1)))
        assertTrue(BrowseTree(courses, stale).children("continue")!!.isEmpty())
    }

    @Test
    fun `fixed nodes use the localized labels`() {
        val tree = BrowseTree(courses, labels = BrowseLabels("Continue listening", "Courses"))
        assertEquals(listOf("Continue listening", "Courses"), tree.children("root")?.map { it.title })
        assertEquals("Courses", tree.item("courses")?.title)
    }

    @Test
    fun `item resolves every id kind`() {
        val tree = BrowseTree(courses)
        assertEquals("root", tree.item("root")?.id)
        assertEquals("Weiterhören", tree.item("continue")?.title)
        assertEquals("Kurse", tree.item("courses")?.title)
        assertEquals("AZ-900", tree.item("course/az900")?.title)
        assertEquals("Agenten", tree.item("chapter/ab730/c3")?.title)
        assertNull(tree.item("chapter/ab730/c9"))
        assertNull(tree.item("chapter/ab730"))
        assertNull(tree.item("course/none"))
        assertNull(tree.item("bogus"))
    }

    @Test
    fun `queue contains all chapters of the course`() {
        val tree = BrowseTree(courses)
        assertEquals(3, tree.queueFor("chapter/ab730/c2").size)
        assertTrue(tree.queueFor("course/ab730").isEmpty())
        assertTrue(tree.queueFor("chapter/none/c1").isEmpty())
    }

    @Test
    fun `search matches chapter numbers and titles`() {
        val tree = BrowseTree(courses)
        assertEquals("chapter/ab730/c3", tree.search("Spiele Kapitel 3 in LearnOnTheRoad").first().id)
        assertEquals("chapter/ab730/c2", tree.search("prompts").first().id)
        assertEquals("chapter/ab730/c2", tree.search("play prompts on LearnOnTheRoad").first().id)
        assertEquals("chapter/ab730/c2", tree.search("play prompts on Learn on the Road").first().id)
        assertEquals("chapter/az900/c1", tree.search("cloud konzepte").first().id)
        assertTrue(tree.search("xyz unbekannt").isEmpty())
    }

    @Test
    fun `empty search resumes last played or first chapter`() {
        assertEquals("chapter/ab730/c1", BrowseTree(courses).search("  ").single().id)
        val state = ListeningState(listOf(ListeningPosition("az900", "c1", 0, 1)))
        assertEquals("chapter/az900/c1", BrowseTree(courses, state).search("").single().id)
        assertTrue(BrowseTree(emptyList()).search("").isEmpty())
    }

    @Test
    fun `chapter ids round trip`() {
        assertEquals("ab730" to "c1", BrowseTree.parseChapterId(BrowseTree.chapterNodeId("ab730", "c1")))
        assertNull(BrowseTree.parseChapterId("course/ab730"))
        assertNull(BrowseTree.parseChapterId("chapter//c1"))
    }
}

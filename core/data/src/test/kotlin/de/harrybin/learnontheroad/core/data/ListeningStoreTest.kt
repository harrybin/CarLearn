package de.harrybin.learnontheroad.core.data

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File

class ListeningStoreTest {
    @TempDir
    lateinit var dir: File

    private var now = 1_000L
    private val file get() = File(dir, "state/listening.json")

    private fun store() = ListeningStore(file) { now }

    @Test
    fun `starts empty when no file exists`() {
        val s = store()
        assertNull(s.state.value.lastPlayed)
        assertEquals(0L, s.state.value.positionFor("a", "c1"))
    }

    @Test
    fun `saves positions, tracks last played and persists`() {
        val s = store()
        s.savePosition("a", "c1", 5_000)
        now = 2_000
        s.savePosition("a", "c2", 7_000)
        now = 3_000
        s.savePosition("a", "c1", -5)
        assertEquals(
            "c1",
            s.state.value.lastPlayed
                ?.chapterId,
        )
        assertEquals(0L, s.state.value.positionFor("a", "c1"))
        assertEquals(2, s.state.value.positions.size)

        val reloaded = store()
        assertEquals(7_000L, reloaded.state.value.positionFor("a", "c2"))
    }

    @Test
    fun `adds and removes bookmarks`() {
        val s = store()
        val b = s.addBookmark("a", "c1", 1_234)
        assertEquals(listOf(b), store().state.value.bookmarks)
        s.removeBookmark(b)
        assertTrue(
            store()
                .state.value.bookmarks
                .isEmpty(),
        )
    }

    @Test
    fun `corrupt file falls back to empty state`() {
        file.parentFile?.mkdirs()
        file.writeText("not json")
        assertTrue(
            store()
                .state.value.positions
                .isEmpty(),
        )
    }

    @Test
    fun `removeCourse drops positions and bookmarks of that course only and persists`() {
        val s = store()
        s.savePosition("a", "c1", 5_000)
        s.addBookmark("a", "c1", 1_000)
        s.savePosition("b", "c1", 3_000)
        s.addBookmark("b", "c1", 2_000)
        s.removeCourse("a")
        assertEquals(
            listOf("b"),
            s.state.value.positions
                .map { it.courseId },
        )
        assertEquals(
            listOf("b"),
            s.state.value.bookmarks
                .map { it.courseId },
        )
        assertEquals(s.state.value, store().state.value)
    }
}

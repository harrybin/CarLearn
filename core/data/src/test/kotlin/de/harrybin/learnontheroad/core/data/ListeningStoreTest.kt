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
        val other = s.addBookmark("b", "c2", 9_876)
        s.savePosition("b", "c2", 777)
        assertEquals(listOf(b, other), store().state.value.bookmarks)
        s.removeBookmark(b)
        assertEquals(listOf(other), store().state.value.bookmarks)
        assertEquals(777L, store().state.value.positionFor("b", "c2"))
        s.removeBookmark(other)
        assertTrue(
            store()
                .state.value.bookmarks
                .isEmpty(),
        )
    }

    @Test
    fun `existing bookmark JSON remains usable`() {
        file.parentFile?.mkdirs()
        file.writeText("""{"bookmarks":[{"courseId":"old","chapterId":"c2","positionMs":1234,"createdAt":99}]}""")
        val s = store()
        val bookmark = Bookmark("old", "c2", 1234, 99)
        assertEquals(listOf(bookmark), s.state.value.bookmarks)
        s.removeBookmark(bookmark)
        assertTrue(
            store()
                .state.value.bookmarks
                .isEmpty(),
        )
    }

    @Test
    fun `failed deletion does not publish an unpersisted state`() {
        val s = store()
        val bookmark = s.addBookmark("a", "c1", 1234)
        file.delete()
        file.mkdirs()
        File(file, "block").writeText("block replacement")
        org.junit.jupiter.api.Assertions
            .assertThrows(java.io.IOException::class.java) { s.removeBookmark(bookmark) }
        assertEquals(listOf(bookmark), s.state.value.bookmarks)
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

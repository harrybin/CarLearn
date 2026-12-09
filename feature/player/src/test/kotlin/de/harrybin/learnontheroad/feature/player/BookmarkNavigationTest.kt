package de.harrybin.learnontheroad.feature.player

import de.harrybin.learnontheroad.core.data.Bookmark
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class BookmarkNavigationTest {
    @Test
    fun `different course or chapter selects exact saved start before playback`() {
        val events = mutableListOf<String>()
        for (currentId in listOf("chapter/other-course/current-chapter", "chapter/current-course/other-chapter", null)) {
            events.clear()
            navigateToBookmark(
                Bookmark("other-course", "other-chapter", 12345, 1),
                currentMediaId = currentId,
                select = { id, position -> events += "select:$id:$position" },
                seek = { events += "seek:$it" },
                play = { events += "play" },
            )
            assertEquals(listOf("select:chapter/other-course/other-chapter:12345", "play"), events)
        }
    }

    @Test
    fun `same item seeks even when already playing without requeue or resume override`() {
        val events = mutableListOf<String>()
        navigateToBookmark(
            Bookmark("course", "chapter", 9876, 1),
            currentMediaId = "chapter/course/chapter",
            select = { id, position -> events += "select:$id:$position" },
            seek = { events += "seek:$it" },
            play = { events += "play" },
        )
        assertEquals(listOf("seek:9876", "play"), events)
    }
}

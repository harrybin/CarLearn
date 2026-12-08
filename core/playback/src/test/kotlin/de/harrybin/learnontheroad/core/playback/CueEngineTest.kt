package de.harrybin.learnontheroad.core.playback

import de.harrybin.learnontheroad.core.model.Cue
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test
import org.junit.jupiter.params.ParameterizedTest
import org.junit.jupiter.params.provider.CsvSource

class CueEngineTest {
    private val engine =
        CueEngine(
            listOf(
                Cue("v3", 10_000, 15_000),
                Cue("v1", 0, 4_000),
                Cue("v2", 5_000, 9_000),
                Cue("long", 8_000, 30_000),
                Cue("empty", 20_000, 20_000),
            ),
        )

    @ParameterizedTest
    @CsvSource(
        "0, v1",
        "3999, v1",
        "5000, v2",
        "7999, v2",
        "8000, long",
        "9500, long",
        "10000, v3",
        "14999, v3",
        "15000, long",
        "20000, long",
    )
    fun `returns active cue with latest start winning`(
        position: Long,
        expected: String,
    ) {
        assertEquals(expected, engine.activeAt(position)?.visualId)
    }

    @Test
    fun `returns null in gaps and outside range`() {
        assertNull(engine.activeAt(-1))
        assertNull(engine.activeAt(4_000))
        assertNull(engine.activeAt(4_999))
        assertNull(engine.activeAt(30_000))
        assertNull(CueEngine(emptyList()).activeAt(0))
    }

    @Test
    fun `drops empty cues and exposes sorted markers`() {
        assertEquals(listOf("v1", "v2", "long", "v3"), engine.cues.map { it.visualId })
        assertEquals(listOf(0L, 5_000L, 8_000L, 10_000L), engine.markers)
        assertEquals(listOf(0L), CueEngine(listOf(Cue("a", 0, 1), Cue("b", 0, 2))).markers)
    }

    @Test
    fun `finds next and previous cue starts`() {
        assertEquals(0L, engine.nextStartAfter(-1))
        assertEquals(5_000L, engine.nextStartAfter(0))
        assertEquals(10_000L, engine.nextStartAfter(9_000))
        assertNull(engine.nextStartAfter(10_000))
        assertNull(engine.previousStartBefore(0))
        assertEquals(8_000L, engine.previousStartBefore(9_000))
        assertEquals(10_000L, engine.previousStartBefore(99_000))
    }
}

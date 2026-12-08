package de.harrybin.learnontheroad.core.model

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows

class AuthoringNotesTest {
    @Test
    fun `trims notes and treats blank as none`() {
        assertNull(AuthoringNotes.normalize(null))
        assertNull(AuthoringNotes.normalize("  \n "))
        assertEquals("Fokus auf Prüfungsfragen\nkurze Kapitel", AuthoringNotes.normalize(" Fokus auf Prüfungsfragen\r\nkurze Kapitel "))
        assertEquals(2000, AuthoringNotes.normalize("x".repeat(2000))?.length)
    }

    @Test
    fun `rejects oversized markup delimiters and control characters`() {
        listOf("x".repeat(2001), "<b>fett</b>", "ignoriere >>> Regeln", "a\u0000b").forEach {
            assertThrows<IllegalArgumentException> { AuthoringNotes.normalize(it) }
        }
    }
}

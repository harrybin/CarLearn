package de.harrybin.learnontheroad.core.model

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertSame
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertDoesNotThrow
import org.junit.jupiter.api.assertThrows

class UiTextTest {
    @Test
    fun `user facing failures carry their text and keep the standard exception types`() {
        assertDoesNotThrow { requireUser(true, 1) }
        assertDoesNotThrow { checkUser(true, 1) }
        val argument = assertThrows<IllegalArgumentException> { requireUser(false, 7, "x") }
        assertEquals(UiText.Res(7, listOf("x")), (argument as UserFacing).uiText)
        val state = assertThrows<IllegalStateException> { checkUser(false, 8) }
        assertEquals(UiText.Res(8), (state as UserFacing).uiText)
        val error = assertThrows<UserFacingStateException> { userError(9, 2) }
        assertEquals(UiText.res(9, 2), error.uiText)
        val cause = RuntimeException()
        assertSame(cause, UserFacingException(UiText.Plain("p"), cause).cause)
    }

    @Test
    fun `log text never needs android resources`() {
        assertEquals("p", UiText.Plain("p").logText)
        assertEquals("res:3[a]", UiText.Res(3, listOf("a")).logText)
        assertEquals("plural:4(2)[]", UiText.Plural(4, 2).logText)
    }
}

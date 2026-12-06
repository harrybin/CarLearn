package de.harrybin.carlearn.core.studio

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.params.ParameterizedTest
import org.junit.jupiter.params.provider.ValueSource

class PairingPayloadTest {
    private val fp = "AB:" + "cd".repeat(31)

    @Test
    fun `parses valid pairing code and normalizes fingerprint`() {
        val p = PairingPayload.parse("carlearn://pair?host=192.168.1.20&port=8765&fp=$fp&token=abcdefghijklmnop_-12")
        assertEquals("192.168.1.20", p.host)
        assertEquals(8765, p.port)
        assertEquals("ab" + "cd".repeat(31), p.certSha256)
        assertEquals("https://192.168.1.20:8765", p.baseUrl)
        assertFalse(p.toString().contains("abcdefghijklmnop"))
    }

    @ParameterizedTest
    @ValueSource(
        strings = [
            "https://pair?host=a&port=1",
            "carlearn://other?host=a",
            "carlearn://pair?port=8765",
            "carlearn://pair?host=a&port=0&fp=x&token=y",
            "carlearn://pair?host=a&port=8765&fp=1234&token=abcdefghijklmnop",
            "carlearn://pair?host=a&port=8765&fp=0000000000000000000000000000000000000000000000000000000000000000&token=short",
            "carlearn://pair?host=a%2Fb&port=8765",
            "::: not a uri",
            "carlearn://pair?host=a&host=b&port=8765&fp=0000000000000000000000000000000000000000000000000000000000000000&token=abcdefghijklmnop",
            "carlearn://pair?host=a&port=8765&fp=0000000000000000000000000000000000000000000000000000000000000000&token=abcdefghijklmnop#fragment",
        ],
    )
    fun `rejects invalid codes`(raw: String) {
        assertThrows<IllegalArgumentException> { PairingPayload.parse(raw) }
    }
}

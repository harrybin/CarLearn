package de.harrybin.learnontheroad.core.studio

import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.model.UserFacing
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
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

    @Test
    fun `scan accepts studio code and shows short fingerprint without token`() {
        val fingerprint = "0123456789abcdef" + "0".repeat(40) + "fedcba98"
        val scanned =
            PairingScan
                .interpret("carlearn://pair?host=192.168.1.20&port=8765&fp=$fingerprint&token=abcdefghijklmnop_-12")
                .getOrThrow()
        assertEquals(fingerprint, scanned.certSha256)
        assertEquals("abcdefghijklmnop_-12", scanned.token)
        assertEquals("0123 4567 … FEDC BA98", scanned.fingerprintShort)
        assertFalse(scanned.fingerprintShort.contains("abcdefghijklmnop"))
    }

    @ParameterizedTest
    @ValueSource(strings = ["", "   ", "https://learn.microsoft.com/", "WIFI:S:home;T:WPA;P:secret;;", "carlearn://pair?host=a&port=8765"])
    fun `scan rejects foreign or broken codes with one message`(raw: String) {
        val error = PairingScan.interpret(raw).exceptionOrNull()
        assertEquals(invalidCode, (error as UserFacing).uiText)
    }

    @Test
    fun `scan rejects missing and oversized payloads`() {
        assertEquals(invalidCode, (PairingScan.interpret(null).exceptionOrNull() as UserFacing).uiText)
        val huge = "carlearn://pair?host=a&port=8765&fp=${"0".repeat(64)}&token=${"a".repeat(3000)}"
        assertEquals(invalidCode, (PairingScan.interpret(huge).exceptionOrNull() as UserFacing).uiText)
    }

    @Test
    fun `closing the scanner is not reported as unavailable scanner`() {
        assertNull(PairingScan.scanFailure(cancelledByUser = true))
        assertEquals(UiText.Res(R.string.studio_scanner_unavailable), PairingScan.scanFailure(cancelledByUser = false))
    }

    @Test
    fun `pairing errors explain expired token, wrong network and certificate`() {
        val expired = UiText.Res(R.string.studio_pairing_expired)
        val unreachable = UiText.Res(R.string.studio_unreachable)
        assertEquals(expired, PairingScan.pairingError(StudioHttpException(401)))
        assertEquals(expired, PairingScan.pairingError(StudioHttpException(403)))
        assertEquals(expired, PairingScan.pairingError(StudioHttpException(400)))
        assertEquals(expired, PairingScan.pairingError(StudioHttpException(410)))
        assertNull(PairingScan.pairingError(StudioHttpException(404)))
        assertEquals(unreachable, PairingScan.pairingError(java.net.ConnectException()))
        assertEquals(unreachable, PairingScan.pairingError(java.net.SocketTimeoutException()))
        assertEquals(UiText.Res(R.string.studio_certificate_mismatch), PairingScan.pairingError(java.security.cert.CertificateException()))
        assertNull(PairingScan.pairingError(StudioHttpException(500)))
        assertNull(PairingScan.pairingError(IllegalStateException()))
    }

    @Test
    fun `manual codes fail with localized reasons`() {
        val error = assertThrows<IllegalArgumentException> { PairingPayload.parse("carlearn://pair?host=a&port=0&fp=x&token=y") }
        assertEquals(UiText.Res(R.string.studio_pairing_field_invalid, listOf("port")), (error as UserFacing).uiText)
        assertEquals(UiText.Res(R.string.studio_error_http, listOf(500)), StudioHttpException(500).uiText)
    }

    private val invalidCode = UiText.Res(R.string.studio_scan_invalid_code)
}

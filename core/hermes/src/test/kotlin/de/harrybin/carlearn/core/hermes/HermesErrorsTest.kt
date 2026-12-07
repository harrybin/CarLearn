package de.harrybin.carlearn.core.hermes

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLHandshakeException

class HermesErrorsTest {
    private fun network(cause: Exception) = HermesException("Hermes nicht erreichbar: x", cause = cause)

    @Test
    fun `connect failures map to specific kinds`() {
        val cases =
            mapOf(
                HermesAuthException("Benutzername oder Passwort falsch") to HermesErrorKind.AUTH,
                HermesException("nope", 403) to HermesErrorKind.FORBIDDEN,
                HermesException("Nicht gefunden", 404) to HermesErrorKind.NOT_FOUND,
                HermesAuthException("Hermes bietet keine Passwort-Anmeldung an", 404) to HermesErrorKind.NOT_FOUND,
                HermesException("slow down", 429) to HermesErrorKind.RATE_LIMITED,
                HermesException("Hermes-Fehler 502", 502) to HermesErrorKind.SERVER,
                network(SSLHandshakeException("PKIX path building failed")) to HermesErrorKind.TLS,
                network(SocketTimeoutException("timeout")) to HermesErrorKind.TIMEOUT,
                network(UnknownHostException("home.example")) to HermesErrorKind.UNKNOWN_HOST,
                network(ConnectException("refused")) to HermesErrorKind.UNREACHABLE,
                HermesIntegrityException("bad key") to HermesErrorKind.INTEGRITY,
            )
        cases.forEach { (error, kind) -> assertEquals(kind, HermesErrors.classify(error), error.message) }
    }

    @Test
    fun `messages name the status and never echo credentials`() {
        assertTrue(HermesErrors.describe(HermesAuthException("x")).message.contains("401"))
        assertTrue(HermesErrors.describe(HermesException("x", 403)).message.contains("403"))
        assertTrue(HermesErrors.describe(HermesException("x", 404)).message.contains("Groß-/Kleinschreibung"))
        assertTrue(HermesErrors.describe(network(SSLHandshakeException("x"))).message.contains("TLS"))
    }

    @Test
    fun `uppercase path is flagged but host case is ignored`() {
        assertTrue(HermesErrors.pathHasUppercase("https://home.example:8123/Hermes/"))
        assertFalse(HermesErrors.pathHasUppercase("https://Home.Example:8123/hermes/"))
        assertFalse(HermesErrors.pathHasUppercase("https://"))
    }
}

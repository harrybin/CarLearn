package de.harrybin.learnontheroad.core.hermes

import de.harrybin.learnontheroad.core.model.UiText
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
                HermesAuthException(UiText.Plain("x")) to HermesErrorKind.AUTH,
                HermesException("nope", 403) to HermesErrorKind.FORBIDDEN,
                HermesException("Nicht gefunden", 404) to HermesErrorKind.NOT_FOUND,
                HermesAuthException(R.string.hermes_no_password_login, 404) to HermesErrorKind.NOT_FOUND,
                HermesException("slow down", 429) to HermesErrorKind.RATE_LIMITED,
                HermesException("Hermes-Fehler 502", 502) to HermesErrorKind.SERVER,
                network(SSLHandshakeException("PKIX path building failed")) to HermesErrorKind.TLS,
                network(SocketTimeoutException("timeout")) to HermesErrorKind.TIMEOUT,
                network(UnknownHostException("home.example")) to HermesErrorKind.UNKNOWN_HOST,
                network(ConnectException("refused")) to HermesErrorKind.UNREACHABLE,
                HermesIntegrityException(UiText.Plain("bad key")) to HermesErrorKind.INTEGRITY,
            )
        cases.forEach { (error, kind) -> assertEquals(kind, HermesErrors.classify(error), error.message) }
    }

    @Test
    fun `each kind maps to its own localized text and never echoes credentials`() {
        assertEquals(UiText.res(R.string.hermes_err_auth_401), HermesErrors.describe(HermesAuthException(UiText.Plain("x"))).text)
        assertEquals(UiText.res(R.string.hermes_err_forbidden), HermesErrors.describe(HermesException("x", 403)).text)
        assertEquals(UiText.res(R.string.hermes_err_not_found), HermesErrors.describe(HermesException("x", 404)).text)
        assertEquals(UiText.res(R.string.hermes_err_tls), HermesErrors.describe(network(SSLHandshakeException("x"))).text)
        assertEquals(UiText.res(R.string.hermes_err_server, 502), HermesErrors.describe(HermesException("x", 502)).text)
        assertEquals(
            UiText.res(R.string.hermes_no_pinned_key),
            HermesErrors.describe(HermesIntegrityException(R.string.hermes_no_pinned_key)).text,
        )
        assertEquals(UiText.res(R.string.hermes_no_session), HermesErrors.describe(HermesAuthException(R.string.hermes_no_session, 0)).text)
        assertEquals(UiText.Plain("boom"), HermesErrors.describe(IllegalStateException("boom")).text)
    }

    @Test
    fun `uppercase path is flagged but host case is ignored`() {
        assertTrue(HermesErrors.pathHasUppercase("https://home.example:8123/Hermes/"))
        assertFalse(HermesErrors.pathHasUppercase("https://Home.Example:8123/hermes/"))
        assertFalse(HermesErrors.pathHasUppercase("https://"))
    }
}

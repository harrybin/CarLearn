package de.harrybin.learnontheroad.core.hermes

import de.harrybin.learnontheroad.core.model.UiText
import mockwebserver3.MockWebServer
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File

class HermesClientTest {
    private val fake = FakeHermes()
    private val server = MockWebServer()
    private lateinit var store: InMemoryHermesStore
    private lateinit var client: HermesClient

    @BeforeEach
    fun setUp() {
        server.dispatcher = fake
        server.start()
        store = InMemoryHermesStore(account = HermesAccount(server.url("/").toString(), "harry", "secret"))
        client = HermesClient(store, allowCleartext = true)
    }

    @AfterEach
    fun tearDown() = server.close()

    @Test
    fun `logs in with the password provider and uses the access token as bearer`() {
        fake.cookiePrefix = "__Host-"
        val info = client.info()
        assertEquals(1, info.apiVersion)
        assertEquals(fake.key.fingerprint, info.signingKey.fingerprint)
        assertEquals(HermesTokens("at-login-1", "rt-login-1", "basic"), store.tokens)
        val apiCall = fake.requests.last()
        assertEquals("Bearer at-login-1", apiCall.headers["Authorization"])
    }

    @Test
    fun `every request carries the app language`() {
        HermesClient(store, allowCleartext = true, language = { "en" }).info()
        assertTrue(fake.requests.isNotEmpty())
        assertTrue(fake.requests.all { it.headers["Accept-Language"] == "en" })
        assertEquals("en", HermesClient.appLanguage(java.util.Locale.US))
        assertEquals("de", HermesClient.appLanguage(java.util.Locale.GERMANY))
        assertEquals("de", HermesClient.appLanguage(java.util.Locale.FRANCE))
    }

    @Test
    fun `refreshes an expired access token and retries once`() {
        client.info()
        fake.expireAccessToken()
        fake.refreshToken = "rt-login-1"
        assertEquals(
            "AB-730",
            client
                .packages()
                .packages
                .single()
                .title,
        )
        assertEquals("at-refreshed", store.tokens?.accessToken)
        assertEquals(1, fake.loginCount)
    }

    @Test
    fun `logs in again when the refresh token is rejected`() {
        client.info()
        fake.expireAccessToken()
        fake.refreshWorks = false
        client.signingKey()
        assertEquals(2, fake.loginCount)
        assertEquals("at-login-2", store.tokens?.accessToken)
    }

    @Test
    fun `wrong password is an auth error`() {
        fake.password = "other"
        val error = assertThrows(HermesAuthException::class.java) { client.info() }
        assertEquals(UiText.res(R.string.hermes_wrong_credentials), error.uiText)
        assertEquals(null, store.tokens)
    }

    @Test
    fun `plugin errors carry code and message`() {
        val error = assertThrows(HermesException::class.java) { client.createJob("https://learn.microsoft.com/x", null) }
        assertEquals(422, error.status)
        assertEquals("language_required", error.code)
        assertEquals(UiText.Plain("Bitte Sprache wählen."), error.uiText)
        assertEquals("queued", client.createJob("https://learn.microsoft.com/x", "de").state)
        assertFalse(
            fake.requests
                .last()
                .body!!
                .utf8()
                .contains("instructions"),
        )
    }

    @Test
    fun `authoring notes are trimmed sent and validated locally`() {
        client.createJob("https://learn.microsoft.com/x", "de", "  Fokus auf Prüfungsfragen ")
        assertTrue(
            fake.requests
                .last()
                .body!!
                .utf8()
                .contains("\"instructions\":\"Fokus auf Prüfungsfragen\""),
        )
        val sent = fake.requests.size
        assertThrows(IllegalArgumentException::class.java) { client.createJob("https://learn.microsoft.com/x", "de", "<b>x</b>") }
        assertEquals(sent, fake.requests.size)
    }

    @Test
    fun `job, cancel and delete`() {
        assertEquals("running", client.jobs().single().state)
        val id = "fedcba9876543210fedcba9876543210"
        assertEquals("running", client.job(id).state)
        assertTrue(client.job(id).isFinished)
        assertEquals("cancelled", client.cancelJob(id).state)
        client.deletePackage(fake.packageId)
        assertEquals("DELETE", fake.requests.last().method)
    }

    @Test
    fun `download verifies size and checksum`(
        @TempDir dir: File,
    ) {
        val target = File(dir, "p.clpkg")
        val sha = client.download(fake.packageId, target, sha256(fake.packageBytes))
        assertEquals(sha256(target.readBytes()), sha)

        assertThrows(HermesIntegrityException::class.java) { client.download(fake.packageId, target, "00".repeat(32)) }
        assertThrows(HermesIntegrityException::class.java) {
            client.download(fake.packageId, target, sha256(fake.packageBytes), maxBytes = 10)
        }
    }

    @Test
    fun `rejects malformed ids before any request`() {
        val before = fake.requests.size
        assertThrows(HermesException::class.java) { client.job("../../auth/logout") }
        assertThrows(HermesException::class.java) { client.download("ABC", File("x"), "") }
        assertEquals(before, fake.requests.size)
    }

    @Test
    fun `unreachable server is reported`() {
        server.close()
        val error = assertThrows(HermesException::class.java) { client.info() }
        assertEquals(R.string.hermes_unreachable_detail, (error.uiText as UiText.Res).id)
    }

    @Test
    fun `missing account is an auth error`() {
        store.account = null
        assertThrows(HermesAuthException::class.java) { client.info() }
    }

    @Test
    fun `base url must be https without credentials`() {
        assertEquals("https://pi.tail1234.ts.net/", HermesClient.normalizeBaseUrl(" pi.tail1234.ts.net ").toString())
        assertEquals("https://host/hermes/", HermesClient.normalizeBaseUrl("https://host/hermes").toString())
        assertThrows(HermesException::class.java) { HermesClient.normalizeBaseUrl("http://192.168.1.5:9119") }
        assertThrows(HermesException::class.java) { HermesClient.normalizeBaseUrl("https://user:pw@host") }
        assertThrows(HermesException::class.java) { HermesClient.normalizeBaseUrl("https://host/?x=1") }
        assertThrows(HermesException::class.java) { HermesClient.normalizeBaseUrl("::::") }
        assertEquals("http://10.0.0.2:9119/", HermesClient.normalizeBaseUrl("http://10.0.0.2:9119", allowCleartext = true).toString())
    }

    @Test
    fun `session cookies are parsed with or without secure prefixes`() {
        val cookies =
            HermesClient.sessionCookies(
                listOf("__Secure-hermes_session_at=abc; Path=/", "hermes_session_rt=\"def\"; HttpOnly", "=broken", "other=1"),
            )
        assertEquals("abc", cookies["hermes_session_at"])
        assertEquals("def", cookies["hermes_session_rt"])
        assertFalse("" in cookies)
    }
}

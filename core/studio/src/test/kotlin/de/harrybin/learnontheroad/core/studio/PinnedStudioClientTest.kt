package de.harrybin.learnontheroad.core.studio

import io.mockk.every
import io.mockk.mockk
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import java.net.InetAddress
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Base64

class PinnedStudioClientTest {
    private fun previewResponse() =
        Json
            .parseToJsonElement(
                """{"title":"AB-730","language":"de","chapterCount":1,"estimatedDurationMinutes":12.5,
                "units":[{"title":"Einführung","url":"https://learn.microsoft.com/de-de/training/unit"}],
                "skills":["KI verstehen"]}""",
            ).let { it as kotlinx.serialization.json.JsonObject }

    @Test
    fun `course preview preserves real chapters skills and duration estimate`() {
        val preview = PinnedStudioClient.reportedPreview("https://learn.microsoft.com/de-de/course", "de", previewResponse())
        assertEquals("AB-730", preview.title)
        assertEquals(12.5f, preview.estimatedDurationMinutes)
        assertEquals("Einführung", preview.units.single().title)
        assertEquals(listOf("KI verstehen"), preview.skills)
    }

    @Test
    fun `course preview rejects mismatched language and chapter count`() {
        assertThrows<IllegalArgumentException> {
            PinnedStudioClient.reportedPreview("https://learn.microsoft.com/course", "en", previewResponse())
        }
        val mismatched =
            kotlinx.serialization.json.JsonObject(
                previewResponse() + ("chapterCount" to kotlinx.serialization.json.JsonPrimitive(2)),
            )
        assertThrows<IllegalArgumentException> {
            PinnedStudioClient.reportedPreview("https://learn.microsoft.com/course", "de", mismatched)
        }
    }

    @Test
    fun `course preview rejects non Learn unit origins`() {
        val unsafe = Json.parseToJsonElement(previewResponse().toString().replace("learn.microsoft.com", "attacker.example"))
        assertThrows<IllegalArgumentException> {
            PinnedStudioClient.reportedPreview("https://learn.microsoft.com/course", "de", unsafe as kotlinx.serialization.json.JsonObject)
        }
    }

    private fun report(
        status: String = "running",
        progress: Float = 0.42f,
        id: String = "job-123",
    ) = buildJsonObject {
        put("id", id)
        put("status", status)
        put("progress", progress)
        put("message", "Kapitel 2 wird vertont")
        put("packageReady", status == "completed")
    }

    @Test
    fun `uses reported progress and real completion status`() {
        val running = PinnedStudioClient.reportedJob("job-123", report())
        assertEquals(0.42f, running.progress)
        assertEquals("Kapitel 2 wird vertont", running.message)
        assertFalse(running.packageReady)
        val completed = PinnedStudioClient.reportedJob("job-123", report("completed", 1f))
        assertTrue(completed.packageReady)
        assertEquals("completed", completed.status)
    }

    @Test
    fun `rejects invalid progress instead of fabricating or clamping it`() {
        listOf(-0.1f, 1.1f, Float.NaN, Float.POSITIVE_INFINITY).forEach { progress ->
            assertThrows<IllegalArgumentException> { PinnedStudioClient.reportedJob("job-123", report(progress = progress)) }
        }
    }

    @Test
    fun `rejects unknown state and mismatched job identity`() {
        assertThrows<IllegalArgumentException> { PinnedStudioClient.reportedJob("job-123", report(status = "imaginary")) }
        assertThrows<IllegalArgumentException> { PinnedStudioClient.reportedJob("job-123", report(id = "other-job")) }
    }

    @Test
    fun `pairing exchanges QR token for persistent access token`() {
        val scanned = PairingPayload("192.168.1.20", 8765, "a".repeat(64), "one_time_scanned_token")
        val response =
            buildJsonObject {
                put("publicKey", Base64.getEncoder().encodeToString(ByteArray(32)))
                put("token", "new_persistent_access_token")
            }
        val trusted = PinnedStudioClient.pairedStudio(scanned, response)
        assertEquals("new_persistent_access_token", trusted.pairing.token)
        assertEquals(scanned.certSha256, trusted.pairing.certSha256)
        val reused =
            buildJsonObject {
                put("publicKey", Base64.getEncoder().encodeToString(ByteArray(32)))
                put("token", scanned.token)
            }
        assertThrows<IllegalArgumentException> { PinnedStudioClient.pairedStudio(scanned, reused) }
    }

    @Test
    fun `trusts only exact DER certificate fingerprint`() {
        val der = byteArrayOf(1, 2, 3, 4)
        val certificate = mockk<X509Certificate>()
        every { certificate.encoded } returns der
        every { certificate.checkValidity() } returns Unit
        val fingerprint = MessageDigest.getInstance("SHA-256").digest(der).joinToString("") { "%02x".format(it) }
        FingerprintTrustManager(fingerprint).checkServerTrusted(arrayOf(certificate), "RSA")
        assertThrows<CertificateException> {
            FingerprintTrustManager("0".repeat(64)).checkServerTrusted(arrayOf(certificate), "RSA")
        }
        assertThrows<CertificateException> { FingerprintTrustManager(fingerprint).checkServerTrusted(emptyArray(), "RSA") }
    }

    @Test
    fun `rejects expired pinned certificate`() {
        val certificate = mockk<X509Certificate>()
        every { certificate.encoded } returns byteArrayOf(1)
        every { certificate.checkValidity() } throws CertificateException("expired")
        val fp = MessageDigest.getInstance("SHA-256").digest(byteArrayOf(1)).joinToString("") { "%02x".format(it) }
        assertThrows<CertificateException> { FingerprintTrustManager(fp).checkServerTrusted(arrayOf(certificate), "RSA") }
    }

    @Test
    fun `rejects public and multicast Studio addresses`() {
        assertTrue(PinnedStudioClient.isLocalAddress(InetAddress.getByName("192.168.1.20")))
        assertTrue(PinnedStudioClient.isLocalAddress(InetAddress.getByName("127.0.0.1")))
        assertFalse(PinnedStudioClient.isLocalAddress(InetAddress.getByName("8.8.8.8")))
        assertFalse(PinnedStudioClient.isLocalAddress(InetAddress.getByName("224.0.0.1")))
        assertFalse(PinnedStudioClient.isLocalAddress(InetAddress.getByName("0.0.0.0")))
    }

    @Test
    fun `source URL must be exact Learn HTTPS origin`() {
        PinnedStudioClient.validateSourceUrl("https://learn.microsoft.com/de-de/training/")
        listOf(
            "http://learn.microsoft.com/x",
            "https://learn.microsoft.com.attacker.example/x",
            "https://secret@learn.microsoft.com/x",
            "https://learn.microsoft.com:8765/x",
        ).forEach { assertThrows<IllegalArgumentException> { PinnedStudioClient.validateSourceUrl(it) } }
    }

    @Test
    fun `prefills only recognizable supported source locale`() {
        assertEquals("de", PinnedStudioClient.sourceLanguage("https://learn.microsoft.com/de-de/training/"))
        assertEquals("en", PinnedStudioClient.sourceLanguage("https://learn.microsoft.com/en-us/training/"))
        assertNull(PinnedStudioClient.sourceLanguage("https://learn.microsoft.com/training/"))
        assertNull(PinnedStudioClient.sourceLanguage("https://learn.microsoft.com/fr-fr/training/"))
        assertNull(PinnedStudioClient.sourceLanguage("https://attacker.example/de-de/training/"))
        assertNull(PinnedStudioClient.sourceLanguage("not a URL"))
    }

    private fun outboxEntry(
        id: String = "a".repeat(32),
        sha: String = "b".repeat(64),
        examCode: String = "GH-200",
        size: Long = 10,
    ) = buildJsonObject {
        put("id", id)
        put("title", "GitHub Actions")
        put("examCode", examCode)
        put("language", "de-DE")
        put("chapterCount", 3)
        put("durationMs", 60000)
        put("sha256", sha)
        put("sizeBytes", size)
    }

    private fun outbox(vararg entries: kotlinx.serialization.json.JsonObject) =
        buildJsonObject { put("packages", kotlinx.serialization.json.JsonArray(entries.toList())) }

    @Test
    fun `outbox entries are parsed and validated`() {
        val parsed = PinnedStudioClient.reportedOutbox(outbox(outboxEntry(), outboxEntry(id = "c".repeat(32), examCode = "")))
        assertEquals(listOf("GH-200 · GitHub Actions", "GitHub Actions"), parsed.map { it.displayTitle })
        assertEquals(10L, parsed.first().sizeBytes)
        for (bad in listOf(
            outboxEntry(id = "../x"),
            outboxEntry(sha = "zz"),
            outboxEntry(examCode = "<b>"),
            outboxEntry(size = 0),
        )) {
            assertThrows<IllegalArgumentException> { PinnedStudioClient.reportedOutbox(outbox(bad)) }
        }
    }

    @Test
    fun `outbox file must match size and sha256`(
        @org.junit.jupiter.api.io.TempDir dir: java.io.File,
    ) {
        val bytes = "paket".toByteArray()
        val file = java.io.File(dir, "p.clpkg").apply { writeBytes(bytes) }
        val sha = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        val entry = PinnedStudioClient.reportedOutbox(outbox(outboxEntry(sha = sha, size = bytes.size.toLong()))).single()
        PinnedStudioClient.verifyOutboxFile(file, entry)
        assertThrows<IllegalArgumentException> { PinnedStudioClient.verifyOutboxFile(file, entry.copy(sha256 = "0".repeat(64))) }
        assertThrows<IllegalArgumentException> { PinnedStudioClient.verifyOutboxFile(file, entry.copy(sizeBytes = 99)) }
    }
}

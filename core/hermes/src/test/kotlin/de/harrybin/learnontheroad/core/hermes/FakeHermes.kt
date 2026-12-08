package de.harrybin.learnontheroad.core.hermes

import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.RecordedRequest
import okio.Buffer
import org.bouncycastle.crypto.params.Ed25519PrivateKeyParameters
import org.bouncycastle.crypto.signers.Ed25519Signer
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import java.util.concurrent.CopyOnWriteArrayList
import java.util.zip.ZipEntry
import java.util.zip.ZipFile
import java.util.zip.ZipOutputStream

/** Bundled AB-730 sample, re-signed by tests with their own key. */
val SAMPLE: File = File("../../app/src/main/assets/packages/ab730.clpkg")

open class TestKey {
    val private = Ed25519PrivateKeyParameters(SecureRandom())
    val publicB64: String = Base64.getEncoder().encodeToString(private.generatePublicKey().encoded)
    open val fingerprint: String = sha256(private.generatePublicKey().encoded)

    fun sign(manifest: ByteArray): String {
        val signer = Ed25519Signer()
        signer.init(true, private)
        val digest = MessageDigest.getInstance("SHA-256").digest(manifest)
        signer.update(digest, 0, digest.size)
        return Base64.getEncoder().encodeToString(signer.generateSignature())
    }
}

fun sha256(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

/** Copies [source] with a fresh signature by [key]; [mutateManifest] allows tampering after signing. */
fun signedPackage(
    key: TestKey,
    source: File = SAMPLE,
    mutateManifest: (ByteArray) -> ByteArray = { it },
    withSignature: Boolean = true,
): ByteArray {
    val out = ByteArrayOutputStream()
    ZipFile(source).use { zip ->
        ZipOutputStream(out).use { target ->
            val entries = zip.entries().toList().filter { !it.isDirectory && it.name != "signature.ed25519" }
            val cuesHash = sha256(zip.getInputStream(zip.getEntry("cues.json")).use { it.readBytes() })
            for (entry in entries) {
                var bytes = zip.getInputStream(entry).use { it.readBytes() }
                if (entry.name == "manifest.json") {
                    // Real Studio/Hermes packages pin cues.json; the hand-built sample does not.
                    val text = bytes.decodeToString()
                    if (!text.contains("\"cues.json\"")) {
                        bytes = text.replaceFirst(Regex("\"files\"\\s*:\\s*\\{"), "\"files\":{\"cues.json\":\"$cuesHash\",").toByteArray()
                    }
                    val signature = key.sign(bytes)
                    bytes = mutateManifest(bytes)
                    if (withSignature) {
                        target.putNextEntry(ZipEntry("signature.ed25519"))
                        target.write(signature.toByteArray())
                        target.closeEntry()
                    }
                }
                target.putNextEntry(ZipEntry(entry.name))
                target.write(bytes)
                target.closeEntry()
            }
        }
    }
    return out.toByteArray()
}

fun sampleCourseId(): String =
    ZipFile(SAMPLE).use { zip ->
        val manifest = zip.getInputStream(zip.getEntry("manifest.json")).use { it.readBytes() }.decodeToString()
        Regex("\"id\"\\s*:\\s*\"([^\"]+)\"").find(manifest)!!.groupValues[1]
    }

/** In-memory imitation of a gated Hermes dashboard with the LearnOnTheRoad plugin mounted. */
class FakeHermes(
    var key: TestKey = TestKey(),
) : Dispatcher() {
    var password = "secret"
    var cookiePrefix = ""
    var accessToken = "at-1"
    var refreshToken = "rt-1"
    var refreshWorks = true
    var loginCount = 0
    var packageBytes: ByteArray = signedPackage(key)
    var packageId = "0123456789abcdef0123456789abcdef"
    var advertisedSha: String? = null
    var jobPolls = 0
    var jobResult = "succeeded"
    val requests = CopyOnWriteArrayList<RecordedRequest>()

    override fun dispatch(request: RecordedRequest): MockResponse {
        requests += request
        val path = request.url.encodedPath
        val body = request.body?.utf8().orEmpty()
        return when {
            path == "/api/auth/providers" ->
                json(
                    """{"providers":[{"name":"oauth","supports_password":false},{"name":"basic","supports_password":true}]}""",
                )
            path == "/auth/password-login" -> login(body)
            path == "/auth/native/refresh" -> refresh(body)
            !path.startsWith("/api/plugins/carlearn/") -> json("""{"detail":"Not Found"}""", 404)
            request.headers["Authorization"] != "Bearer $accessToken" -> json("""{"error":"session_expired"}""", 401)
            else -> plugin(request.method!!, path.removePrefix("/api/plugins/carlearn/"), body)
        }
    }

    private fun login(body: String): MockResponse {
        loginCount++
        if (!body.contains("\"provider\":\"basic\"") || !body.contains("\"password\":\"$password\"")) {
            return json("""{"detail":"Invalid credentials"}""", 401)
        }
        accessToken = "at-login-$loginCount"
        refreshToken = "rt-login-$loginCount"
        return MockResponse
            .Builder()
            .code(200)
            .body("""{"ok":true,"next":"/"}""")
            .addHeader("Set-Cookie", "${cookiePrefix}hermes_session_at=$accessToken; Path=/; HttpOnly; Secure")
            .addHeader("Set-Cookie", "${cookiePrefix}hermes_session_rt=$refreshToken; Path=/; HttpOnly; Secure")
            .addHeader("Set-Cookie", "${cookiePrefix}hermes_session_provider=basic; Path=/")
            .build()
    }

    private fun refresh(body: String): MockResponse {
        if (!refreshWorks || !body.contains(refreshToken)) return json("""{"error":"session_expired"}""", 401)
        accessToken = "at-refreshed"
        refreshToken = "rt-refreshed"
        return json(
            """{"access_token":"$accessToken","refresh_token":"$refreshToken","token_type":"Bearer","expires_at":1,"provider":"basic"}""",
        )
    }

    fun expireAccessToken() {
        accessToken = "at-expired-server-side"
    }

    private fun packageJson(): String =
        """{"id":"$packageId","courseId":"${sampleCourseId()}","title":"AB-730","language":"de-DE","durationMs":60000,
           "chapterCount":2,"size":${packageBytes.size},"sha256":"${advertisedSha ?: sha256(packageBytes)}",
           "sourceUrl":"https://learn.microsoft.com/de-de/x","createdAt":1}"""

    private fun jobJson(state: String): String =
        """{"id":"fedcba9876543210fedcba9876543210","url":"https://learn.microsoft.com/de-de/x","language":"de","origin":"app",
           "state":"$state","stage":"tts","progress":0.5,"message":"läuft","packageId":${if (state == "succeeded") "\"$packageId\"" else "null"},
           "title":"AB-730","durationMs":60000,"error":${if (state == "failed") "\"kaputt\"" else "null"},"createdAt":1,"updatedAt":2}"""

    private fun plugin(
        method: String,
        path: String,
        body: String,
    ): MockResponse =
        when {
            path == "info" ->
                json(
                    """{"apiVersion":1,"plugin":"carlearn","languages":{"de":"Deutsch","en":"Englisch"},"allowedHosts":["learn.microsoft.com"],
                       "storage":{"count":1,"bytes":10,"quotaBytes":100},
                       "signingKey":{"algorithm":"Ed25519","publicKey":"${key.publicB64}","fingerprint":"${key.fingerprint}"}}""",
                )
            path == "signing-key" -> json("""{"algorithm":"Ed25519","publicKey":"${key.publicB64}","fingerprint":"${key.fingerprint}"}""")
            path == "packages" -> json("""{"packages":[${packageJson()}],"storage":{"count":1,"bytes":10,"quotaBytes":100}}""")
            path == "packages/$packageId/download" ->
                MockResponse
                    .Builder()
                    .code(200)
                    .body(Buffer().write(packageBytes))
                    .addHeader("X-Content-SHA256", sha256(packageBytes))
                    .build()
            path == "packages/$packageId" && method == "DELETE" -> json("""{"ok":true}""")
            path == "jobs" && method == "POST" ->
                if (body.contains("\"language\"")) {
                    json(jobJson("queued"))
                } else {
                    json("""{"ok":false,"error":"language_required","message":"Bitte Sprache wählen."}""", 422)
                }
            path == "jobs" -> json("""{"jobs":[${jobJson("running")}]}""")
            path.startsWith("jobs/") && method == "DELETE" -> json(jobJson("cancelled"))
            path.startsWith("jobs/") -> json(jobJson(if (++jobPolls >= 2) jobResult else "running"))
            else -> json("""{"ok":false,"error":"not_found","message":"Unbekannt."}""", 404)
        }

    private fun json(
        body: String,
        code: Int = 200,
    ): MockResponse =
        MockResponse
            .Builder()
            .code(code)
            .addHeader("Content-Type", "application/json")
            .body(body)
            .build()
}

package de.harrybin.carlearn.core.studio

import de.harrybin.carlearn.core.model.AuthoringNotes
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.float
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import kotlinx.serialization.json.put
import java.io.File
import java.io.IOException
import java.net.InetAddress
import java.net.URI
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.Base64
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

class StudioHttpException(
    val status: Int,
) : IOException("Studio antwortet mit HTTP $status")

data class StudioModel(
    val id: String,
    val name: String,
)

data class StudioJob(
    val id: String,
    val status: String,
    val progress: Float,
    val message: String,
    val packageReady: Boolean,
)

data class PreviewUnit(
    val title: String,
    val url: String,
)

data class StudioPreview(
    val sourceUrl: String,
    val title: String,
    val language: String,
    val chapterCount: Int,
    val estimatedDurationMinutes: Float,
    val units: List<PreviewUnit>,
    val skills: List<String>,
)

/** Trust is the QR certificate's exact DER digest, not the platform CA list or a permissive TLS mode. */
class FingerprintTrustManager(
    private val fingerprint: String,
) : X509TrustManager {
    override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()

    override fun checkClientTrusted(
        chain: Array<X509Certificate>,
        authType: String,
    ): Unit = throw CertificateException("Client certificates unsupported")

    override fun checkServerTrusted(
        chain: Array<X509Certificate>,
        authType: String,
    ) {
        val leaf = chain.firstOrNull() ?: throw CertificateException("Zertifikat fehlt")
        val digest = MessageDigest.getInstance("SHA-256").digest(leaf.encoded).joinToString("") { "%02x".format(it) }
        if (digest != fingerprint) throw CertificateException("Studio-Zertifikat stimmt nicht mit dem Pairing-Code überein")
        leaf.checkValidity()
    }
}

class PinnedStudioClient(
    private val pairing: PairingPayload,
) : StudioClient {
    private val tls =
        SSLContext.getInstance("TLS").apply {
            init(null, arrayOf(FingerprintTrustManager(pairing.certSha256)), null)
        }

    private fun connection(
        path: String,
        method: String = "GET",
    ): HttpsURLConnection {
        require(path.startsWith("/") && !path.startsWith("//"))
        val addresses = InetAddress.getAllByName(pairing.host)
        require(addresses.isNotEmpty() && addresses.all(::isLocalAddress)) { "Studio muss im lokalen Netzwerk liegen" }
        return (URI(pairing.baseUrl + path).toURL().openConnection() as HttpsURLConnection).apply {
            sslSocketFactory = tls.socketFactory
            // A self-signed LAN certificate need not contain the scanned hostname; its exact DER pin is the identity.
            hostnameVerifier = javax.net.ssl.HostnameVerifier { _, _ -> true }
            instanceFollowRedirects = false
            connectTimeout = 15_000
            readTimeout = if (path == "/preview") 300_000 else 30_000
            requestMethod = method
            setRequestProperty("Authorization", "Bearer ${pairing.token}")
        }
    }

    private suspend fun json(
        path: String,
        body: JsonObject? = null,
        idempotencyKey: String? = null,
    ): JsonObject =
        withContext(Dispatchers.IO) {
            val connection = connection(path, if (body == null) "GET" else "POST")
            try {
                if (body != null) {
                    connection.doOutput = true
                    connection.setRequestProperty("Content-Type", "application/json")
                    idempotencyKey?.let { connection.setRequestProperty("Idempotency-Key", it) }
                    connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
                }
                if (connection.responseCode !in 200..299) throw StudioHttpException(connection.responseCode)
                val bytes = connection.inputStream.use { it.readNBytesBounded(1024 * 1024) }
                Json.parseToJsonElement(bytes.toString(Charsets.UTF_8)).jsonObject
            } finally {
                connection.disconnect()
            }
        }

    override suspend fun pair(): TrustedStudio = pairedStudio(pairing, json("/pair"))

    override suspend fun models(): List<StudioModel> =
        json("/models").getValue("models").jsonArray.map {
            val model = it.jsonObject
            StudioModel(model.getValue("id").jsonPrimitive.content, model.getValue("name").jsonPrimitive.content)
        }

    override suspend fun preview(
        url: String,
        language: String,
    ): StudioPreview {
        validateSourceUrl(url)
        require(language in setOf("de", "en")) { "Bitte eine Hörbuchsprache wählen" }
        val response =
            json(
                "/preview",
                buildJsonObject {
                    put("url", url)
                    put("language", language)
                },
            )
        return reportedPreview(url, language, response)
    }

    override suspend fun submit(
        url: String,
        language: String,
        model: String?,
        idempotencyKey: String,
        instructions: String?,
    ): String {
        validateSourceUrl(url)
        val notes = AuthoringNotes.normalize(instructions)
        require(language in setOf("de", "en")) { "Bitte Deutsch oder Englisch als Hörbuchsprache wählen" }
        val body =
            buildJsonObject {
                put("url", url)
                put("language", language)
                model?.takeIf { it.isNotBlank() }?.let { put("model", it) }
                notes?.let { put("instructions", it) }
            }
        return json("/jobs", body, idempotencyKey)
            .getValue("id")
            .jsonPrimitive.content
            .also(::validateJobId)
    }

    override suspend fun job(id: String): StudioJob {
        validateJobId(id)
        return reportedJob(id, json("/jobs/$id"))
    }

    override suspend fun download(
        id: String,
        target: File,
    ) = withContext(Dispatchers.IO) {
        validateJobId(id)
        val connection = connection("/jobs/$id/package")
        try {
            if (connection.responseCode !in 200..299) throw StudioHttpException(connection.responseCode)
            connection.inputStream.use { input ->
                val outputStream =
                    try {
                        target.outputStream()
                    } catch (error: IOException) {
                        throw IllegalStateException("Lernpaket kann nicht gespeichert werden. Bitte freien Speicher prüfen.", error)
                    }
                outputStream.use { output ->
                    val buffer = ByteArray(64 * 1024)
                    var total = 0L
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        total += count
                        require(total <= 1024L * 1024 * 1024) { "Lernpaket zu groß" }
                        try {
                            output.write(buffer, 0, count)
                        } catch (error: IOException) {
                            throw IllegalStateException("Lernpaket kann nicht gespeichert werden. Bitte freien Speicher prüfen.", error)
                        }
                    }
                }
            }
        } finally {
            connection.disconnect()
        }
    }

    override suspend fun outbox(): List<OutboxPackage> = reportedOutbox(json("/outbox"))

    override suspend fun received(id: String) =
        withContext(Dispatchers.IO) {
            require(OUTBOX_ID.matches(id)) { "Ungültige Paket-ID" }
            val connection = connection("/outbox/$id/received", "POST")
            try {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write("{}".toByteArray(Charsets.UTF_8)) }
                // 404: already confirmed or withdrawn on the PC; the course is imported either way.
                if (connection.responseCode !in 200..299 && connection.responseCode != 404) {
                    throw StudioHttpException(connection.responseCode)
                }
            } finally {
                connection.disconnect()
            }
        }

    companion object {
        private val OUTBOX_ID = Regex("^[0-9a-f]{32}$")
        private val SHA256 = Regex("^[0-9a-f]{64}$")
        private const val MAX_PACKAGE_BYTES = 1024L * 1024 * 1024

        internal fun reportedOutbox(response: JsonObject): List<OutboxPackage> {
            val packages = response.getValue("packages").jsonArray
            require(packages.size <= 100) { "Zu viele freigegebene Kurse" }
            return packages.map {
                val item = it.jsonObject
                val id = item.getValue("id").jsonPrimitive.content
                require(OUTBOX_ID.matches(id)) { "Ungültige Paket-ID" }
                val sha =
                    item
                        .getValue("sha256")
                        .jsonPrimitive.content
                        .lowercase()
                require(SHA256.matches(sha)) { "Ungültige Paket-Prüfsumme" }
                val size = item.getValue("sizeBytes").jsonPrimitive.long
                require(size in 1..MAX_PACKAGE_BYTES) { "Ungültige Paketgröße" }
                val examCode = item["examCode"]?.jsonPrimitive?.content.orEmpty()
                require(examCode.isEmpty() || Regex("^[A-Z]{2,5}-[0-9]{2,4}$").matches(examCode)) { "Ungültiger Prüfungscode" }
                OutboxPackage(
                    id = id,
                    title =
                        item
                            .getValue("title")
                            .jsonPrimitive.content
                            .filterNot(Char::isISOControl)
                            .take(200),
                    examCode = examCode,
                    language =
                        item["language"]
                            ?.jsonPrimitive
                            ?.content
                            .orEmpty()
                            .take(16),
                    chapterCount = item["chapterCount"]?.jsonPrimitive?.int?.coerceIn(0, 1000) ?: 0,
                    durationMs = item["durationMs"]?.jsonPrimitive?.long?.coerceAtLeast(0) ?: 0,
                    sha256 = sha,
                    sizeBytes = size,
                )
            }
        }

        /** Streams [file] through SHA-256 and rejects it unless size and digest match the outbox entry. */
        fun verifyOutboxFile(
            file: File,
            expected: OutboxPackage,
        ) {
            require(file.length() == expected.sizeBytes) { "Übertragung unvollständig. Bitte erneut senden." }
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    digest.update(buffer, 0, count)
                }
            }
            val actual = digest.digest().joinToString("") { "%02x".format(it) }
            require(actual == expected.sha256) { "Prüfsumme des übertragenen Kurses stimmt nicht. Bitte erneut senden." }
        }

        internal fun reportedPreview(
            url: String,
            language: String,
            response: JsonObject,
        ): StudioPreview {
            val reportedLanguage =
                response
                    .getValue("language")
                    .jsonPrimitive.content
                    .substringBefore('-')
            require(reportedLanguage == language) { "Studio-Vorschau hat eine andere Sprache" }
            val count = response.getValue("chapterCount").jsonPrimitive.int
            require(count in 1..1000) { "Ungültige Kapitelanzahl" }
            val minutes = response.getValue("estimatedDurationMinutes").jsonPrimitive.float
            require(minutes.isFinite() && minutes >= 0) { "Ungültige Hörzeitschätzung" }
            val units =
                response.getValue("units").jsonArray.map {
                    val unit = it.jsonObject
                    val source = unit.getValue("url").jsonPrimitive.content
                    validateSourceUrl(source)
                    PreviewUnit(
                        unit
                            .getValue("title")
                            .jsonPrimitive.content
                            .take(1000),
                        source,
                    )
                }
            require(units.size == count) { "Kapitelanzahl stimmt nicht mit der Vorschau überein" }
            val skills = response["skills"]
            val skillTexts =
                when (skills) {
                    is JsonArray -> skills.map { if (it is JsonPrimitive) it.content else it.toString() }
                    is JsonPrimitive -> listOf(skills.content)
                    else -> emptyList()
                }
            return StudioPreview(
                url,
                response
                    .getValue("title")
                    .jsonPrimitive.content
                    .take(1000),
                language,
                count,
                minutes,
                units,
                skillTexts.map { it.take(2000) },
            )
        }

        internal fun reportedJob(
            id: String,
            response: JsonObject,
        ): StudioJob {
            val status = response.getValue("status").jsonPrimitive.content
            require(status in setOf("queued", "running", "completed", "failed")) { "Unbekannter Studio-Status" }
            val progress = response.getValue("progress").jsonPrimitive.float
            require(progress.isFinite() && progress in 0f..1f) { "Ungültiger Studio-Fortschritt" }
            require(response.getValue("id").jsonPrimitive.content == id) { "Falscher Studio-Auftrag" }
            return StudioJob(
                id,
                status,
                progress,
                response["message"]
                    ?.jsonPrimitive
                    ?.content
                    .orEmpty()
                    .take(500),
                response.getValue("packageReady").jsonPrimitive.boolean,
            )
        }

        internal fun pairedStudio(
            scanned: PairingPayload,
            response: JsonObject,
        ): TrustedStudio {
            val key = Base64.getDecoder().decode(response.getValue("publicKey").jsonPrimitive.content)
            require(key.size == 32) { "Studio-Signaturschlüssel ungültig" }
            val token = response.getValue("token").jsonPrimitive.content
            require(Regex("[A-Za-z0-9_-]{16,128}").matches(token)) { "Studio-Zugangstoken ungültig" }
            require(token != scanned.token) { "Studio muss einen neuen dauerhaften Zugangstoken ausstellen" }
            return TrustedStudio(scanned.copy(token = token), key)
        }

        fun sourceLanguage(raw: String): String? =
            runCatching {
                val uri = URI(raw.trim())
                if (uri.host != "learn.microsoft.com") return@runCatching null
                when (
                    uri.path
                        .split('/')
                        .getOrNull(1)
                        ?.lowercase()
                ) {
                    "de-de" -> "de"
                    "en-us", "en-gb" -> "en"
                    else -> null
                }
            }.getOrNull()

        fun isLocalAddress(address: InetAddress): Boolean =
            !address.isMulticastAddress &&
                !address.isAnyLocalAddress &&
                (address.isLoopbackAddress || address.isSiteLocalAddress || address.isLinkLocalAddress)

        fun validateSourceUrl(raw: String) {
            val uri = URI(raw)
            require(
                uri.scheme == "https" &&
                    uri.host == "learn.microsoft.com" &&
                    uri.userInfo == null &&
                    (uri.port == -1 || uri.port == 443) &&
                    raw.length <= 4096,
            ) { "Bitte eine HTTPS-URL von learn.microsoft.com eingeben" }
        }

        private fun validateJobId(id: String) {
            require(Regex("[A-Za-z0-9_-]{1,128}").matches(id)) { "Ungültige Auftrags-ID" }
        }
    }
}

private fun java.io.InputStream.readNBytesBounded(limit: Int): ByteArray {
    val output = java.io.ByteArrayOutputStream()
    val buffer = ByteArray(8192)
    while (true) {
        val count = read(buffer)
        if (count < 0) break
        require(output.size() + count <= limit) { "Studio-Antwort zu groß" }
        output.write(buffer, 0, count)
    }
    return output.toByteArray()
}

package de.harrybin.carlearn.core.studio

import java.net.URI
import java.net.URLDecoder

/**
 * Content of the pairing QR code shown by CarLearn Studio:
 * `carlearn://pair?host=192.168.1.20&port=8765&fp=<sha256 of TLS cert, hex>&token=<one-time token>`.
 *
 * The app pins [certSha256] for all later TLS connections and stores the token in the Keystore.
 */
data class PairingPayload(
    val host: String,
    val port: Int,
    val certSha256: String,
    val token: String,
) {
    val baseUrl: String get() = "https://$host:$port"

    override fun toString(): String = "PairingPayload(host=$host, port=$port, certSha256=$certSha256, token=***)"

    companion object {
        private val HEX_SHA256 = Regex("^[0-9a-f]{64}$")
        private val TOKEN = Regex("^[A-Za-z0-9_-]{16,128}$")
        private val HOST = Regex("^[A-Za-z0-9.-]{1,253}$")

        fun parse(raw: String): PairingPayload {
            val uri = runCatching { URI(raw.trim()) }.getOrElse { throw IllegalArgumentException("Kein gültiger Pairing-Code") }
            require(uri.scheme == "carlearn" && uri.host == "pair") { "Kein CarLearn-Pairing-Code" }
            require(uri.userInfo == null && uri.fragment == null && uri.path.isNullOrEmpty()) { "Ungültiger Pairing-Code" }
            val keys =
                uri.rawQuery
                    .orEmpty()
                    .split('&')
                    .map { it.substringBefore('=') }
            require(keys.size == 4 && keys.toSet() == setOf("host", "port", "fp", "token")) { "Ungültige Pairing-Parameter" }
            val params =
                uri.rawQuery
                    .orEmpty()
                    .split('&')
                    .filter { it.contains('=') }
                    .associate {
                        val (k, v) = it.split('=', limit = 2)
                        k to URLDecoder.decode(v, "UTF-8")
                    }
            val host = params["host"]?.takeIf { HOST.matches(it) } ?: throw IllegalArgumentException("host fehlt")
            val port = params["port"]?.toIntOrNull()?.takeIf { it in 1..65535 } ?: throw IllegalArgumentException("port ungültig")
            val fp =
                params["fp"]?.lowercase()?.replace(":", "")?.takeIf { HEX_SHA256.matches(it) }
                    ?: throw IllegalArgumentException("fp ungültig")
            val token = params["token"]?.takeIf { TOKEN.matches(it) } ?: throw IllegalArgumentException("token ungültig")
            return PairingPayload(host, port, fp, token)
        }
    }
}

/** State of a Studio generation job as reported to the app. */
sealed interface JobState {
    data class Queued(
        val jobId: String,
    ) : JobState

    data class Running(
        val jobId: String,
        val step: String,
        val progress: Float,
    ) : JobState

    data class Ready(
        val jobId: String,
        val packageUrl: String,
    ) : JobState

    data class Failed(
        val jobId: String,
        val message: String,
    ) : JobState
}

/** Authenticated, certificate-pinned protocol for CarLearn Studio on the local network. */
interface StudioClient {
    suspend fun pair(): TrustedStudio

    suspend fun models(): List<StudioModel>

    suspend fun preview(
        url: String,
        language: String,
    ): StudioPreview

    suspend fun submit(
        url: String,
        language: String,
        model: String?,
        idempotencyKey: String,
    ): String

    suspend fun job(id: String): StudioJob

    suspend fun download(
        id: String,
        target: java.io.File,
    )
}

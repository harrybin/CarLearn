package de.harrybin.learnontheroad.core.studio

import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.model.UserFacingException
import de.harrybin.learnontheroad.core.model.requireUser
import java.net.URI
import java.net.URLDecoder

/**
 * Content of the pairing QR code shown by LearnOnTheRoad Studio:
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

    /** First and last 8 hex digits of the pinned certificate, grouped for visual comparison with Studio. */
    val fingerprintShort: String
        get() {
            fun group(part: String) = part.uppercase().chunked(4).joinToString(" ")
            return "${group(certSha256.take(8))} … ${group(certSha256.takeLast(8))}"
        }

    override fun toString(): String = "PairingPayload(host=$host, port=$port, certSha256=$certSha256, token=***)"

    companion object {
        private val HEX_SHA256 = Regex("^[0-9a-f]{64}$")
        private val TOKEN = Regex("^[A-Za-z0-9_-]{16,128}$")
        private val HOST = Regex("^[A-Za-z0-9.-]{1,253}$")

        fun parse(raw: String): PairingPayload {
            val uri =
                runCatching {
                    URI(
                        raw.trim(),
                    )
                }.getOrElse { throw UserFacingException(UiText.Res(R.string.studio_pairing_code_invalid)) }
            requireUser(uri.scheme == "carlearn" && uri.host == "pair", R.string.studio_pairing_not_learnontheroad)
            requireUser(uri.userInfo == null && uri.fragment == null && uri.path.isNullOrEmpty(), R.string.studio_pairing_code_invalid)
            val keys =
                uri.rawQuery
                    .orEmpty()
                    .split('&')
                    .map { it.substringBefore('=') }
            requireUser(keys.size == 4 && keys.toSet() == setOf("host", "port", "fp", "token"), R.string.studio_pairing_params_invalid)
            val params =
                uri.rawQuery
                    .orEmpty()
                    .split('&')
                    .filter { it.contains('=') }
                    .associate {
                        val (k, v) = it.split('=', limit = 2)
                        k to URLDecoder.decode(v, "UTF-8")
                    }
            val host =
                params["host"]?.takeIf { HOST.matches(it) }
                    ?: throw UserFacingException(UiText.Res(R.string.studio_pairing_field_invalid, listOf("host")))
            val port =
                params["port"]?.toIntOrNull()?.takeIf { it in 1..65535 }
                    ?: throw UserFacingException(UiText.Res(R.string.studio_pairing_field_invalid, listOf("port")))
            val fp =
                params["fp"]?.lowercase()?.replace(":", "")?.takeIf { HEX_SHA256.matches(it) }
                    ?: throw UserFacingException(UiText.Res(R.string.studio_pairing_field_invalid, listOf("fp")))
            val token =
                params["token"]?.takeIf { TOKEN.matches(it) }
                    ?: throw UserFacingException(UiText.Res(R.string.studio_pairing_field_invalid, listOf("token")))
            return PairingPayload(host, port, fp, token)
        }
    }
}

/** Interprets a scanned QR code or opened deep link; anything but a valid pairing code is rejected with one clear message. */
object PairingScan {
    val INVALID_CODE: Int = R.string.studio_scan_invalid_code
    private const val MAX_LENGTH = 2048
    val SCANNER_UNAVAILABLE: Int = R.string.studio_scanner_unavailable

    /** Message after a scanner failure; a scan the user closed deliberately is not an error. */
    fun scanFailure(cancelledByUser: Boolean): UiText? = if (cancelledByUser) null else UiText.Res(SCANNER_UNAVAILABLE)

    fun interpret(raw: String?): Result<PairingPayload> {
        if (raw.isNullOrBlank() || raw.length > MAX_LENGTH) return Result.failure(UserFacingException(UiText.Res(INVALID_CODE)))
        return try {
            Result.success(PairingPayload.parse(raw))
        } catch (error: IllegalArgumentException) {
            Result.failure(UserFacingException(UiText.Res(INVALID_CODE), error))
        }
    }

    /**
     * Pairing-specific explanation, or null when the generic error text applies.
     * Studio answers a reused one-time token on /pair with HTTP 400, older or stricter builds may use 401/403/410.
     */
    fun pairingError(error: Throwable): UiText? =
        when (error) {
            is StudioHttpException ->
                if (error.status in setOf(400, 401, 403, 410)) UiText.Res(R.string.studio_pairing_expired) else null
            is java.net.ConnectException, is java.net.NoRouteToHostException, is java.net.SocketTimeoutException,
            is java.net.UnknownHostException,
            -> UiText.Res(R.string.studio_unreachable)
            is javax.net.ssl.SSLException, is java.security.cert.CertificateException -> UiText.Res(R.string.studio_certificate_mismatch)
            else -> null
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

/** Authenticated, certificate-pinned protocol for LearnOnTheRoad Studio on the local network. */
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
        instructions: String? = null,
    ): String

    suspend fun job(id: String): StudioJob

    suspend fun download(
        id: String,
        target: java.io.File,
    )

    /** Courses the user released on the PC with "An Handy senden" that the phone has not confirmed yet. */
    suspend fun outbox(): List<OutboxPackage> = emptyList()

    /** Confirms an imported outbox package so the PC shows it as delivered. */
    suspend fun received(id: String) {}
}

/** One entry of the PC app's `GET /outbox`; [sha256] is the digest of the whole .clpkg file. */
data class OutboxPackage(
    val id: String,
    val title: String,
    val examCode: String,
    val language: String,
    val chapterCount: Int,
    val durationMs: Long,
    val sha256: String,
    val sizeBytes: Long,
) {
    val displayTitle: String get() = if (examCode.isBlank()) title else "$examCode · $title"
}

package de.harrybin.learnontheroad.core.hermes

import de.harrybin.learnontheroad.core.model.AuthoringNotes
import de.harrybin.learnontheroad.core.model.UiText
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.security.MessageDigest
import java.util.Locale
import java.util.concurrent.TimeUnit

/**
 * Client for the LearnOnTheRoad plugin API of a self-hosted Hermes dashboard (`/api/plugins/carlearn/`).
 *
 * Authentication mirrors the AllFather app: `POST /auth/password-login` yields the session cookies, whose
 * access token is then sent as `Authorization: Bearer`; on 401 the refresh token is rotated via
 * `POST /auth/native/refresh`, and if that fails the stored credentials log in again.
 * Tokens and passwords are never logged.
 */
class HermesClient(
    private val store: HermesStore,
    private val http: OkHttpClient = defaultHttpClient(),
    private val allowCleartext: Boolean = false,
    /** Language of the app UI, sent as `Accept-Language` so plugin messages match it. */
    private val language: () -> String = { appLanguage() },
) {
    private val json =
        Json {
            ignoreUnknownKeys = true
            explicitNulls = false
        }

    fun info(): HermesInfo = getJson("info")

    fun signingKey(): SigningKey = getJson("signing-key")

    fun packages(): PackageList = getJson("packages")

    fun jobs(): List<RemoteJob> = getJson<JobList>("jobs").jobs

    fun job(id: String): RemoteJob = getJson("jobs/${checkId(id)}")

    fun createJob(
        url: String,
        language: String?,
        instructions: String? = null,
    ): RemoteJob {
        val body =
            json
                .encodeToString(CreateJobBody.serializer(), CreateJobBody(url, language, AuthoringNotes.normalize(instructions)))
                .toRequestBody(JSON)
        return authed({ Request.Builder().url(api("jobs")).post(body) }) { json.decodeFromString(it.body.string()) }
    }

    fun cancelJob(id: String): RemoteJob =
        authed({ Request.Builder().url(api("jobs/${checkId(id)}")).delete() }) { json.decodeFromString(it.body.string()) }

    fun deletePackage(id: String) {
        authed({ Request.Builder().url(api("packages/${checkId(id)}")).delete() }) { }
    }

    /**
     * Streams package [id] into [target]. Fails if it is larger than [maxBytes] or if its SHA-256 differs from
     * [expectedSha256] or the server's `X-Content-SHA256` header. Returns the SHA-256 of the written file.
     */
    fun download(
        id: String,
        target: File,
        expectedSha256: String,
        maxBytes: Long = MAX_PACKAGE_BYTES,
    ): String =
        authed({ Request.Builder().url(api("packages/${checkId(id)}/download")).get() }) { response ->
            val declared = response.body.contentLength()
            if (declared > maxBytes) throw HermesIntegrityException(R.string.hermes_package_too_large_bytes, declared.toString())
            val digest = MessageDigest.getInstance("SHA-256")
            var total = 0L
            response.body.byteStream().use { input ->
                target.outputStream().use { output ->
                    val buffer = ByteArray(BUFFER)
                    while (true) {
                        val read = input.read(buffer)
                        if (read < 0) break
                        total += read
                        if (total > maxBytes) throw HermesIntegrityException(R.string.hermes_package_too_large)
                        digest.update(buffer, 0, read)
                        output.write(buffer, 0, read)
                    }
                }
            }
            val actual = digest.digest().toHex()
            val header = response.header("X-Content-SHA256")?.lowercase()
            if (actual != expectedSha256.lowercase() || (header != null && header != actual)) {
                throw HermesIntegrityException(R.string.hermes_checksum_mismatch)
            }
            actual
        }

    /** Logs in with the stored account and stores fresh tokens. */
    @Synchronized
    fun login(): HermesTokens {
        val account = store.account ?: throw HermesAuthException(R.string.hermes_not_configured, 0)
        val base = baseUrl(account.baseUrl)
        val provider = passwordProvider(base)
        val payload =
            buildJsonObject {
                put("provider", provider)
                put("username", account.username)
                put("password", account.password)
            }.toString()
        val request =
            Request
                .Builder()
                .url(base.resolve("auth/password-login")!!)
                .post(payload.toRequestBody(JSON))
                .build()
        return execute(request).use { response ->
            when (response.code) {
                200 -> Unit
                401 -> throw HermesAuthException(R.string.hermes_wrong_credentials)
                404 -> throw HermesAuthException(R.string.hermes_no_password_login, 404)
                429 -> throw HermesException(R.string.hermes_too_many_attempts, 429, "rate_limited")
                else -> throw error(response)
            }
            val cookies = sessionCookies(response.headers("Set-Cookie"))
            val access = cookies["hermes_session_at"]
            val refresh = cookies["hermes_session_rt"]
            if (access.isNullOrEmpty() || refresh.isNullOrEmpty()) {
                throw HermesAuthException(R.string.hermes_no_session, 0)
            }
            HermesTokens(access, refresh, cookies["hermes_session_provider"] ?: provider).also { store.tokens = it }
        }
    }

    private fun passwordProvider(base: HttpUrl): String {
        val request =
            Request
                .Builder()
                .url(base.resolve("api/auth/providers")!!)
                .get()
                .build()
        val providers =
            execute(request).use { response ->
                if (!response.isSuccessful) throw error(response)
                json
                    .parseToJsonElement(response.body.string())
                    .jsonObject["providers"]
                    ?.jsonArray
                    .orEmpty()
                    .map { it.jsonObject }
                    .filter { it["supports_password"]?.jsonPrimitive?.booleanOrNull == true }
                    .mapNotNull { it["name"]?.jsonPrimitive?.contentOrNull }
            }
        return providers.firstOrNull { it == "basic" } ?: providers.firstOrNull()
            ?: throw HermesAuthException(R.string.hermes_no_password_login, 0)
    }

    @Synchronized
    private fun renew(stale: HermesTokens): HermesTokens {
        val current = store.tokens
        if (current != null && current != stale) return current
        val account = store.account ?: throw HermesAuthException(R.string.hermes_not_configured, 0)
        val payload =
            buildJsonObject {
                put("refresh_token", stale.refreshToken)
                put("provider", stale.provider)
            }.toString()
        val request =
            Request
                .Builder()
                .url(baseUrl(account.baseUrl).resolve("auth/native/refresh")!!)
                .post(payload.toRequestBody(JSON))
                .build()
        return execute(request).use { response ->
            when {
                response.isSuccessful -> {
                    val body = json.parseToJsonElement(response.body.string()).jsonObject
                    val access = body["access_token"]?.jsonPrimitive?.contentOrNull
                    val refresh = body["refresh_token"]?.jsonPrimitive?.contentOrNull
                    if (access.isNullOrEmpty() || refresh.isNullOrEmpty()) {
                        null
                    } else {
                        HermesTokens(access, refresh, body["provider"]?.jsonPrimitive?.contentOrNull ?: stale.provider)
                            .also { store.tokens = it }
                    }
                }
                response.code == 401 || response.code == 400 -> null
                else -> throw error(response)
            }
        } ?: login()
    }

    private inline fun <reified T> getJson(path: String): T =
        authed({ Request.Builder().url(api(path)).get() }) { json.decodeFromString<T>(it.body.string()) }

    private fun <T> authed(
        build: () -> Request.Builder,
        handle: (Response) -> T,
    ): T {
        val first = build()
        val tokens = store.tokens ?: login()
        var response = execute(first.header("Authorization", "Bearer ${tokens.accessToken}").build())
        if (response.code == 401) {
            response.close()
            val renewed = renew(tokens)
            response = execute(build().header("Authorization", "Bearer ${renewed.accessToken}").build())
        }
        return response.use {
            if (it.code == 401) throw HermesAuthException(R.string.hermes_session_expired)
            if (!it.isSuccessful) throw error(it)
            handle(it)
        }
    }

    private fun execute(request: Request): Response =
        try {
            http.newCall(request.newBuilder().header("Accept-Language", language()).build()).execute()
        } catch (e: IOException) {
            throw HermesException(UiText.res(R.string.hermes_unreachable_detail, e.message ?: e.javaClass.simpleName), cause = e)
        }

    private fun error(response: Response): HermesException {
        val text = runCatching { response.body.string() }.getOrDefault("")
        val body = runCatching { json.parseToJsonElement(text).jsonObject }.getOrNull()
        val code = body?.get("error")?.jsonPrimitive?.contentOrNull
        val message =
            (body?.get("message") ?: body?.get("detail"))
                ?.jsonPrimitive
                ?.contentOrNull
                ?.let { UiText.Plain(it) }
                ?: when (response.code) {
                    404 -> UiText.res(R.string.hermes_plugin_not_found)
                    else -> UiText.res(R.string.hermes_error_status, response.code)
                }
        return HermesException(message, response.code, code)
    }

    private fun api(path: String): HttpUrl {
        val account = store.account ?: throw HermesAuthException(R.string.hermes_not_configured, 0)
        return baseUrl(account.baseUrl).resolve("api/plugins/carlearn/$path")!!
    }

    private fun baseUrl(raw: String): HttpUrl = normalizeBaseUrl(raw, allowCleartext)

    companion object {
        const val MAX_PACKAGE_BYTES = 1024L * 1024 * 1024
        private const val BUFFER = 64 * 1024
        private val JSON = "application/json".toMediaType()
        private val ID = Regex("^[0-9a-f]{32}$")
        private val COOKIE_PREFIXES = listOf("__Host-", "__Secure-")

        /** The app's UI language as Hermes understands it: English for English locales, German otherwise (app fallback). */
        fun appLanguage(locale: Locale = Locale.getDefault()): String = if (locale.language == "en") "en" else "de"

        fun defaultHttpClient(): OkHttpClient =
            OkHttpClient
                .Builder()
                .connectTimeout(15, TimeUnit.SECONDS)
                .readTimeout(60, TimeUnit.SECONDS)
                .followRedirects(false)
                .build()

        /**
         * Validates the user-entered Hermes address. Only https is accepted (cleartext is disabled app-wide);
         * credentials, query and fragment are rejected; a missing scheme defaults to https.
         */
        fun normalizeBaseUrl(
            raw: String,
            allowCleartext: Boolean = false,
        ): HttpUrl {
            val trimmed = raw.trim()
            val withScheme = if ("://" in trimmed) trimmed else "https://$trimmed"
            val url = withScheme.toHttpUrlOrNull() ?: throw HermesException(R.string.hermes_invalid_address)
            if (url.scheme != "https" && !allowCleartext) throw HermesException(R.string.hermes_https_required)
            if (url.username.isNotEmpty() || url.password.isNotEmpty() || url.query != null || url.fragment != null) {
                throw HermesException(R.string.hermes_address_extras)
            }
            val path = url.encodedPath.trimEnd('/') + "/"
            return url.newBuilder().encodedPath(path).build()
        }

        fun checkId(id: String): String =
            id.takeIf { ID.matches(it) } ?: throw HermesException(R.string.hermes_invalid_id, 404, "invalid_id")

        /** Extracts cookie values from `Set-Cookie` headers, ignoring `__Host-`/`__Secure-` prefixes. */
        internal fun sessionCookies(headers: List<String>): Map<String, String> =
            headers
                .mapNotNull { header ->
                    val pair = header.substringBefore(';')
                    val name = pair.substringBefore('=', "").trim()
                    if (name.isEmpty()) return@mapNotNull null
                    val plain = COOKIE_PREFIXES.fold(name) { acc, prefix -> acc.removePrefix(prefix) }
                    plain to pair.substringAfter('=').trim().trim('"')
                }.toMap()

        internal fun ByteArray.toHex(): String = joinToString("") { "%02x".format(it) }
    }
}

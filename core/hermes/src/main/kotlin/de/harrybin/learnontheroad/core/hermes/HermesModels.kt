package de.harrybin.learnontheroad.core.hermes

import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.model.UserFacing
import kotlinx.serialization.Serializable

/** Connection settings entered by the user. The password is kept so expired sessions can re-login silently. */
data class HermesAccount(
    val baseUrl: String,
    val username: String,
    val password: String,
)

/** Dashboard session tokens (same flow as the AllFather app: password login, Bearer, native refresh). */
@Serializable
data class HermesTokens(
    val accessToken: String,
    val refreshToken: String,
    val provider: String,
)

/** Ed25519 key the app pinned on first connect (trust on first use). */
@Serializable
data class PinnedKey(
    val publicKey: String,
    val fingerprint: String,
)

@Serializable
data class SigningKey(
    val algorithm: String,
    val publicKey: String,
    val fingerprint: String,
)

@Serializable
data class StorageUsage(
    val count: Int = 0,
    val bytes: Long = 0,
    val quotaBytes: Long = 0,
)

@Serializable
data class HermesInfo(
    val apiVersion: Int,
    val plugin: String = "carlearn",
    val languages: Map<String, String> = emptyMap(),
    val allowedHosts: List<String> = emptyList(),
    val storage: StorageUsage = StorageUsage(),
    val signingKey: SigningKey,
)

@Serializable
data class RemotePackage(
    val id: String,
    val courseId: String,
    val title: String,
    val language: String,
    val durationMs: Long = 0,
    val chapterCount: Int = 0,
    val size: Long = 0,
    val sha256: String,
    val sourceUrl: String = "",
    val createdAt: Long = 0,
)

@Serializable
data class PackageList(
    val packages: List<RemotePackage> = emptyList(),
    val storage: StorageUsage = StorageUsage(),
)

@Serializable
data class RemoteJob(
    val id: String,
    val url: String,
    val language: String? = null,
    val origin: String = "",
    val state: String,
    val stage: String = "",
    val progress: Double = 0.0,
    val message: String = "",
    val packageId: String? = null,
    val title: String? = null,
    val durationMs: Long? = null,
    val error: String? = null,
    val createdAt: Long = 0,
    val updatedAt: Long = 0,
) {
    val isFinished: Boolean get() = state in FINISHED

    companion object {
        val FINISHED = setOf("succeeded", "failed", "cancelled")
    }
}

@Serializable
internal data class JobList(
    val jobs: List<RemoteJob> = emptyList(),
)

@Serializable
internal data class CreateJobBody(
    val url: String,
    val language: String? = null,
    val instructions: String? = null,
)

/** Hermes failure; [uiText] is a localized app text or the server's own (already localized) message. */
open class HermesException(
    override val uiText: UiText,
    val status: Int = 0,
    val code: String? = null,
    cause: Throwable? = null,
) : Exception(uiText.logText, cause),
    UserFacing {
    constructor(message: String, status: Int = 0, code: String? = null, cause: Throwable? = null) :
        this(UiText.Plain(message), status, code, cause)

    constructor(id: Int, status: Int = 0, code: String? = null, cause: Throwable? = null) :
        this(UiText.Res(id), status, code, cause)
}

/** Login failed or the session cannot be renewed: the user must check the credentials. */
class HermesAuthException(
    uiText: UiText,
    status: Int = 401,
) : HermesException(uiText, status, "auth") {
    constructor(id: Int, status: Int = 401) : this(UiText.Res(id), status)
}

/** Package bytes or signature do not match: never imported. */
class HermesIntegrityException(
    uiText: UiText,
) : HermesException(uiText, code = "integrity") {
    constructor(id: Int, vararg args: Any) : this(UiText.Res(id, args.toList()))
}

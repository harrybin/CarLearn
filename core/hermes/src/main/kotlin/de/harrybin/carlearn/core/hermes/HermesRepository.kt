package de.harrybin.carlearn.core.hermes

import de.harrybin.carlearn.core.data.CourseRepository
import de.harrybin.carlearn.core.model.Course
import java.io.File

data class HermesPackageItem(
    val remote: RemotePackage,
    val installed: Boolean,
)

data class HermesConnection(
    val info: HermesInfo,
    val fingerprint: String,
)

/**
 * Downloads packages from Hermes, verifies them against the pinned signing key and installs them through the
 * regular [CourseRepository] import (which re-checks structure, paths, sizes and media checksums).
 * All methods block; call them off the main thread.
 */
class HermesRepository(
    private val store: HermesStore,
    private val courses: CourseRepository,
    private val cacheDir: File,
    private val allowCleartext: Boolean = false,
    private val client: HermesClient = HermesClient(store, allowCleartext = allowCleartext),
) {
    val account: HermesAccount? get() = store.account
    val pinnedKey: PinnedKey? get() = store.pinnedKey

    /**
     * Logs in with [account] and pins the plugin's signing key on first use. If a key is already pinned for the
     * same address and Hermes now presents another one, the connection is refused unless [trustNewKey] is set.
     * Nothing is persisted when the connection fails.
     */
    fun connect(
        account: HermesAccount,
        trustNewKey: Boolean = false,
    ): HermesConnection {
        val normalized = account.copy(baseUrl = HermesClient.normalizeBaseUrl(account.baseUrl, allowCleartext).toString())
        val previous = Triple(store.account, store.tokens, store.pinnedKey)
        val sameServer = previous.first?.baseUrl == normalized.baseUrl
        store.account = normalized
        store.tokens = null
        try {
            client.login()
            val info = client.info()
            val key = info.signingKey
            val fingerprint = PackageSignatureVerifier.fingerprint(key.publicKey)
            if (!key.algorithm.equals("Ed25519", ignoreCase = true) || fingerprint != key.fingerprint.lowercase()) {
                throw HermesIntegrityException("Hermes meldet einen ungültigen Signaturschlüssel")
            }
            val pinned = previous.third.takeIf { sameServer }
            if (pinned != null && pinned.fingerprint != fingerprint && !trustNewKey) {
                throw KeyChangedException(pinned.fingerprint, fingerprint)
            }
            store.pinnedKey = PinnedKey(key.publicKey, fingerprint)
            return HermesConnection(info, fingerprint)
        } catch (e: Exception) {
            store.account = previous.first
            store.tokens = previous.second
            store.pinnedKey = previous.third
            throw e
        }
    }

    /** Verifies the stored session and that Hermes still presents the pinned signing key. */
    fun check(): HermesInfo {
        val pinned = store.pinnedKey ?: throw HermesIntegrityException("Kein vertrauter Hermes-Schlüssel – bitte neu verbinden")
        val info = client.info()
        val fingerprint = PackageSignatureVerifier.fingerprint(info.signingKey.publicKey)
        if (fingerprint != pinned.fingerprint) throw KeyChangedException(pinned.fingerprint, fingerprint)
        return info
    }

    fun disconnect() = store.clear()

    fun packages(): List<HermesPackageItem> = client.packages().packages.map { HermesPackageItem(it, courses.isInstalled(it.courseId)) }

    fun install(remote: RemotePackage): Course {
        val key = store.pinnedKey ?: throw HermesIntegrityException("Kein vertrauter Hermes-Schlüssel – bitte neu verbinden")
        cacheDir.mkdirs()
        val temp = File.createTempFile("hermes-", ".clpkg", cacheDir)
        try {
            client.download(remote.id, temp, remote.sha256)
            PackageSignatureVerifier.verify(temp, key.publicKey)
            val raw =
                java.util.Base64
                    .getDecoder()
                    .decode(key.publicKey.trim())
            return temp.inputStream().use { courses.import(it, raw) }
        } finally {
            temp.delete()
        }
    }

    fun createJob(
        url: String,
        language: String?,
        instructions: String? = null,
    ): RemoteJob = client.createJob(url, language, instructions)

    fun job(id: String): RemoteJob = client.job(id)

    fun cancelJob(id: String): RemoteJob = client.cancelJob(id)

    fun deleteRemote(id: String) = client.deletePackage(id)
}

class KeyChangedException(
    val pinnedFingerprint: String,
    val newFingerprint: String,
) : HermesException(
        "Der Signaturschlüssel von Hermes hat sich geändert. Nur bestätigen, wenn du das Plugin bewusst neu eingerichtet hast.",
        code = "key_changed",
    )

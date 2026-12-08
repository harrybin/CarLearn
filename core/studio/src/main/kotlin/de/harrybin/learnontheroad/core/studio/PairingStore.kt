package de.harrybin.learnontheroad.core.studio

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import de.harrybin.learnontheroad.core.model.checkUser
import de.harrybin.learnontheroad.core.model.requireUser
import de.harrybin.learnontheroad.core.model.userError
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class TrustedStudio(
    val pairing: PairingPayload,
    val publicKey: ByteArray,
) {
    override fun toString(): String = "TrustedStudio(${pairing.host})"
}

data class StudioRequest(
    val url: String?,
    val file: String?,
    val model: String?,
    val language: String?,
    val fingerprint: String,
    val publicKey: String,
    val submissionId: String,
    val createdAt: Long,
    val jobId: String?,
    val instructions: String? = null,
)

/** Only authenticated ciphertext is stored on disk. The AES key is non-exportable in Android Keystore. */
class PairingStore(
    context: Context,
) {
    private val preferences = context.getSharedPreferences("studio", Context.MODE_PRIVATE)

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        return KeyGenerator
            .getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
            .apply {
                init(
                    KeyGenParameterSpec
                        .Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                        .build(),
                )
            }.generateKey()
    }

    fun save(studio: TrustedStudio) {
        val text =
            buildJsonObject {
                put("host", studio.pairing.host)
                put("port", studio.pairing.port)
                put("fp", studio.pairing.certSha256)
                put("token", studio.pairing.token)
                put("key", Base64.getEncoder().encodeToString(studio.publicKey))
            }.toString()
        synchronized(LOCK) {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
            val blob = cipher.iv + cipher.doFinal(text.toByteArray(Charsets.UTF_8))
            checkUser(
                preferences.edit().putString("pairing", Base64.getEncoder().encodeToString(blob)).commit(),
                R.string.studio_error_pairing_save,
            )
        }
    }

    fun load(): TrustedStudio? =
        synchronized(LOCK) {
            val encoded = preferences.getString("pairing", null) ?: return@synchronized null
            val blob = Base64.getDecoder().decode(encoded)
            requireUser(blob.size > 28, R.string.studio_error_stored_pairing_invalid)
            val cipher =
                Cipher.getInstance("AES/GCM/NoPadding").apply {
                    init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, blob.copyOfRange(0, 12)))
                }
            val value = Json.parseToJsonElement(cipher.doFinal(blob.copyOfRange(12, blob.size)).toString(Charsets.UTF_8)).jsonObject

            fun field(name: String) = value.getValue(name).jsonPrimitive.content
            TrustedStudio(
                PairingPayload(field("host"), field("port").toInt(), field("fp"), field("token")),
                Base64.getDecoder().decode(field("key")).also { require(it.size == 32) },
            )
        }

    fun jobId(workId: String): String? = preferences.getString("job-$workId", null)

    fun saveJobId(
        workId: String,
        jobId: String,
    ) {
        checkUser(preferences.edit().putString("job-$workId", jobId).commit(), R.string.studio_error_job_save)
    }

    fun saveRequest(
        id: String,
        request: StudioRequest,
    ) {
        val text =
            buildJsonObject {
                request.url?.let { put("url", it) }
                request.file?.let { put("file", it) }
                request.model?.let { put("model", it) }
                request.language?.let { put("language", it) }
                request.jobId?.let { put("jobId", it) }
                request.instructions?.let { put("instructions", it) }
                put("fingerprint", request.fingerprint)
                put("publicKey", request.publicKey)
                put("submissionId", request.submissionId)
                put("createdAt", request.createdAt)
            }.toString()
        checkUser(preferences.edit().putString("request-$id", text).commit(), R.string.studio_error_job_save)
    }

    fun request(id: String): StudioRequest? {
        val text = preferences.getString("request-$id", null) ?: return null
        val value = Json.parseToJsonElement(text).jsonObject

        fun field(name: String) = value[name]?.jsonPrimitive?.content
        return StudioRequest(
            field("url"),
            field("file"),
            field("model"),
            field("language"),
            field("fingerprint") ?: userError(R.string.studio_error_job_data_missing),
            field("publicKey") ?: userError(R.string.studio_error_job_data_missing),
            field("submissionId") ?: userError(R.string.studio_error_job_data_missing),
            field("createdAt")?.toLong() ?: 0,
            field("jobId"),
            field("instructions"),
        )
    }

    companion object {
        private const val ALIAS = "carlearn-studio-pairing-v1"
        private val LOCK = Any()
    }
}

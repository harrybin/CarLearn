package de.harrybin.learnontheroad.core.hermes

import android.content.Context
import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import kotlinx.serialization.json.Json
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * [HermesStore] backed by private SharedPreferences. Password and session tokens are encrypted with an AES-GCM key
 * that lives in the Android Keystore and never leaves it; the app excludes these prefs from backups
 * (`allowBackup=false`). Address, user name and the public signing key are not secret and stored in clear text.
 */
class AndroidHermesStore(
    context: Context,
) : HermesStore {
    private val prefs: SharedPreferences = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    private val cipher = KeystoreCipher(KEY_ALIAS)
    private val json = Json { ignoreUnknownKeys = true }

    override var account: HermesAccount?
        get() {
            val url = prefs.getString(URL, null) ?: return null
            val user = prefs.getString(USER, null) ?: return null
            val password = decrypt(PASSWORD) ?: return null
            return HermesAccount(url, user, password)
        }
        set(value) {
            prefs
                .edit()
                .apply {
                    if (value == null) {
                        remove(URL).remove(USER).remove(PASSWORD)
                    } else {
                        putString(URL, value.baseUrl).putString(USER, value.username).putString(PASSWORD, cipher.encrypt(value.password))
                    }
                }.commit()
        }

    override var tokens: HermesTokens?
        get() = decrypt(TOKENS)?.let { runCatching { json.decodeFromString(HermesTokens.serializer(), it) }.getOrNull() }
        set(value) {
            prefs
                .edit()
                .apply {
                    if (value ==
                        null
                    ) {
                        remove(TOKENS)
                    } else {
                        putString(TOKENS, cipher.encrypt(json.encodeToString(HermesTokens.serializer(), value)))
                    }
                }.commit()
        }

    override var pinnedKey: PinnedKey?
        get() = prefs.getString(PINNED, null)?.let { runCatching { json.decodeFromString(PinnedKey.serializer(), it) }.getOrNull() }
        set(value) {
            prefs
                .edit()
                .apply {
                    if (value == null) remove(PINNED) else putString(PINNED, json.encodeToString(PinnedKey.serializer(), value))
                }.commit()
        }

    /** Undecryptable values (e.g. after a Keystore reset) are treated as missing so the user simply logs in again. */
    private fun decrypt(key: String): String? = prefs.getString(key, null)?.let { runCatching { cipher.decrypt(it) }.getOrNull() }

    private companion object {
        const val PREFS = "hermes"
        const val KEY_ALIAS = "carlearn.hermes.v1"
        const val URL = "url"
        const val USER = "user"
        const val PASSWORD = "password"
        const val TOKENS = "tokens"
        const val PINNED = "pinned_key"
    }
}

/** AES-256-GCM with a non-exportable Android Keystore key. Output: base64(iv || ciphertext). */
internal class KeystoreCipher(
    private val alias: String,
) {
    fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val iv = cipher.iv
        val encrypted = cipher.doFinal(plain.toByteArray(Charsets.UTF_8))
        return Base64.getEncoder().encodeToString(iv + encrypted)
    }

    fun decrypt(encoded: String): String {
        val bytes = Base64.getDecoder().decode(encoded)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(TAG_BITS, bytes, 0, IV_BYTES))
        return cipher.doFinal(bytes, IV_BYTES, bytes.size - IV_BYTES).toString(Charsets.UTF_8)
    }

    private fun key(): SecretKey {
        val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
        (keyStore.getKey(alias, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
        generator.init(
            KeyGenParameterSpec
                .Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return generator.generateKey()
    }

    private companion object {
        const val ANDROID_KEYSTORE = "AndroidKeyStore"
        const val TRANSFORMATION = "AES/GCM/NoPadding"
        const val TAG_BITS = 128
        const val IV_BYTES = 12
    }
}

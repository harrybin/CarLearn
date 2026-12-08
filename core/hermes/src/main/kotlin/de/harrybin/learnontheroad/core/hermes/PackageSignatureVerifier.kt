package de.harrybin.learnontheroad.core.hermes

import org.bouncycastle.crypto.params.Ed25519PublicKeyParameters
import org.bouncycastle.crypto.signers.Ed25519Signer
import java.io.File
import java.security.MessageDigest
import java.util.Base64
import java.util.zip.ZipFile

/**
 * Verifies `signature.ed25519` of a downloaded `.clpkg` against a pinned key.
 * The signature is base64 Ed25519 over the raw SHA-256 of the unmodified `manifest.json` bytes
 * (see docs/package-format.md); the manifest in turn pins every media file by SHA-256.
 */
object PackageSignatureVerifier {
    private const val MANIFEST = "manifest.json"
    private const val SIGNATURE = "signature.ed25519"
    private const val MAX_MANIFEST_BYTES = 4L * 1024 * 1024
    private const val MAX_SIGNATURE_BYTES = 1024L

    /** SHA-256 hex fingerprint of a base64 raw Ed25519 public key; throws if the key is malformed. */
    fun fingerprint(publicKeyBase64: String): String {
        val raw = decodeKey(publicKeyBase64)
        return MessageDigest.getInstance("SHA-256").digest(raw).joinToString("") { "%02x".format(it) }
    }

    fun verify(
        packageFile: File,
        publicKeyBase64: String,
    ) {
        val key = Ed25519PublicKeyParameters(decodeKey(publicKeyBase64), 0)
        val (manifest, signatureText) =
            try {
                ZipFile(packageFile).use { zip ->
                    read(zip, MANIFEST, MAX_MANIFEST_BYTES) to read(zip, SIGNATURE, MAX_SIGNATURE_BYTES)
                }
            } catch (e: java.io.IOException) {
                throw HermesIntegrityException(R.string.hermes_not_archive)
            }
        val signature =
            runCatching { Base64.getDecoder().decode(signatureText.toString(Charsets.US_ASCII).trim()) }
                .getOrNull()
                ?.takeIf { it.size == Ed25519PublicKeyParameters.KEY_SIZE * 2 }
                ?: throw HermesIntegrityException(R.string.hermes_signature_format)
        val signer = Ed25519Signer()
        signer.init(false, key)
        val digest = MessageDigest.getInstance("SHA-256").digest(manifest)
        signer.update(digest, 0, digest.size)
        if (!signer.verifySignature(signature)) throw HermesIntegrityException(R.string.hermes_signature_mismatch)
    }

    private fun read(
        zip: ZipFile,
        name: String,
        limit: Long,
    ): ByteArray {
        val entry = zip.getEntry(name) ?: throw HermesIntegrityException(R.string.hermes_entry_missing, name)
        zip.getInputStream(entry).use { input ->
            val bytes = input.readNBytesCompat(limit + 1)
            if (bytes.size > limit) throw HermesIntegrityException(R.string.hermes_entry_too_large, name)
            return bytes
        }
    }

    private fun java.io.InputStream.readNBytesCompat(max: Long): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(8192)
        var total = 0L
        while (total < max) {
            val read = read(buffer, 0, minOf(buffer.size.toLong(), max - total).toInt())
            if (read < 0) break
            out.write(buffer, 0, read)
            total += read
        }
        return out.toByteArray()
    }

    private fun decodeKey(publicKeyBase64: String): ByteArray =
        runCatching { Base64.getDecoder().decode(publicKeyBase64.trim()) }
            .getOrNull()
            ?.takeIf { it.size == Ed25519PublicKeyParameters.KEY_SIZE }
            ?: throw HermesIntegrityException(R.string.hermes_invalid_key)
}

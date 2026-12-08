package de.harrybin.learnontheroad.core.data

import de.harrybin.learnontheroad.core.model.Course
import de.harrybin.learnontheroad.core.model.InvalidPackageException
import de.harrybin.learnontheroad.core.model.ManifestParser
import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.model.checkUser
import org.bouncycastle.crypto.params.Ed25519PublicKeyParameters
import org.bouncycastle.crypto.signers.Ed25519Signer
import java.io.File
import java.io.InputStream
import java.security.MessageDigest
import java.util.Base64
import java.util.zip.ZipInputStream

/**
 * Safely extracts a `.clpkg` (ZIP) into `<coursesDir>/<courseId>/`.
 *
 * Defences against hostile packages:
 * - Zip-Slip: only whitelisted relative paths, checked again via canonical path.
 * - Zip bombs: limits for entry count, per-entry size and total size (counted while inflating).
 * - File types: only manifest.json, cues.json, signature and listed media files.
 * - Integrity: SHA-256 of every media file must match `manifest.files`.
 * - Atomicity: extraction goes to a staging dir and is moved into place only when valid.
 */
class PackageImporter(
    private val coursesDir: File,
    private val limits: Limits = Limits(),
) {
    data class Limits(
        val maxEntries: Int = 2_000,
        val maxEntryBytes: Long = 200L * 1024 * 1024,
        val maxTotalBytes: Long = 1024L * 1024 * 1024,
        val maxJsonBytes: Long = 4L * 1024 * 1024,
    )

    fun import(
        input: InputStream,
        trustedPublicKey: ByteArray,
        checkActive: () -> Unit = {},
    ): Course = install(input, trustedPublicKey, checkActive)

    /** Only the APK's explicitly named, read-only sample asset may use this compatibility path. */
    internal fun importBundledSample(input: InputStream): Course = install(input, null) {}

    private fun install(
        input: InputStream,
        trustedPublicKey: ByteArray?,
        checkActive: () -> Unit,
    ): Course {
        coursesDir.mkdirs()
        val staging = File(coursesDir, ".staging-${System.nanoTime()}")
        try {
            extract(input, staging, checkActive)
            checkActive()
            val course = verify(staging, trustedPublicKey, checkActive)
            checkActive()
            val target = File(coursesDir, course.id)
            val backup = File(coursesDir, ".backup-${course.id}")
            if (backup.exists() && !target.exists()) checkUser(backup.renameTo(target), R.string.data_error_restore)
            if (backup.exists()) checkUser(backup.deleteRecursively(), R.string.data_error_backup_delete)
            val replaced = target.exists()
            if (replaced) checkUser(target.renameTo(backup), R.string.data_error_replace)
            if (!staging.renameTo(target)) {
                if (replaced) checkUser(backup.renameTo(target), R.string.data_error_restore)
                throw InvalidPackageException("Kurs konnte nicht installiert werden", uiText = UiText.Res(R.string.data_error_install))
            }
            backup.deleteRecursively()
            return course
        } finally {
            if (staging.exists()) staging.deleteRecursively()
        }
    }

    private fun extract(
        input: InputStream,
        staging: File,
        checkActive: () -> Unit,
    ) {
        staging.mkdirs()
        val stagingCanonical = staging.canonicalFile
        var entries = 0
        var total = 0L
        val seen = mutableSetOf<String>()
        ZipInputStream(input).use { zip ->
            while (true) {
                checkActive()
                val entry = zip.nextEntry ?: break
                if (++entries > limits.maxEntries) throw InvalidPackageException("Too many entries")
                if (entry.isDirectory) throw InvalidPackageException("Directory entries are not allowed")
                val name = entry.name
                if (!isAllowedEntry(name)) throw InvalidPackageException("Entry not allowed: $name")
                if (!seen.add(name)) throw InvalidPackageException("Duplicate entry: $name")
                val out = File(staging, name)
                if (!out.canonicalPath.startsWith(stagingCanonical.path + File.separator)) {
                    throw InvalidPackageException("Entry escapes package: $name")
                }
                out.parentFile?.mkdirs()
                val maxBytes = if (name.endsWith(".json")) limits.maxJsonBytes else limits.maxEntryBytes
                var written = 0L
                out.outputStream().use { os ->
                    val buffer = ByteArray(64 * 1024)
                    while (true) {
                        val read = zip.read(buffer)
                        if (read < 0) break
                        written += read
                        total += read
                        if (written > maxBytes) throw InvalidPackageException("Entry too large: $name")
                        if (total > limits.maxTotalBytes) throw InvalidPackageException("Package too large")
                        os.write(buffer, 0, read)
                    }
                }
            }
        }
    }

    private fun isAllowedEntry(name: String): Boolean =
        name in metaFiles ||
            ManifestParser.isSafePath(name, ManifestParser.allowedAudioExtensions + ManifestParser.allowedImageExtensions)

    private fun verify(
        staging: File,
        trustedPublicKey: ByteArray?,
        checkActive: () -> Unit,
    ): Course {
        val manifest = File(staging, MANIFEST)
        val cues = File(staging, CUES)
        if (!manifest.isFile || !cues.isFile) throw InvalidPackageException("manifest.json or cues.json missing")
        if (trustedPublicKey != null) {
            val signature = File(staging, SIGNATURE)
            if (!signature.isFile ||
                signature.length() > 256
            ) {
                throw InvalidPackageException(
                    "Paketsignatur fehlt oder ist ungültig",
                    uiText = UiText.Res(R.string.data_error_signature_missing),
                )
            }
            val valid =
                runCatching {
                    require(trustedPublicKey.size == 32)
                    val bytes = Base64.getDecoder().decode(signature.readText().trim())
                    require(bytes.size == 64)
                    val digest = MessageDigest.getInstance("SHA-256").digest(manifest.readBytes())
                    Ed25519Signer().run {
                        init(false, Ed25519PublicKeyParameters(trustedPublicKey, 0))
                        update(digest, 0, digest.size)
                        verifySignature(bytes)
                    }
                }.getOrDefault(false)
            if (!valid) {
                throw InvalidPackageException(
                    "Paketsignatur stimmt nicht mit dem gekoppelten Studio überein",
                    uiText = UiText.Res(R.string.data_error_signature_mismatch),
                )
            }
        }
        val course = ManifestParser.parse(manifest.readText(), cues.readText())
        if (trustedPublicKey != null && CUES !in course.manifest.files) {
            throw InvalidPackageException(
                "cues.json ist nicht durch das signierte Manifest geschützt",
                uiText = UiText.Res(R.string.data_error_cues_unsigned),
            )
        }
        course.manifest.files.forEach { (path, expected) ->
            checkActive()
            val file = File(staging, path)
            if (!file.isFile) throw InvalidPackageException("Missing file $path")
            if (sha256(file, checkActive) != expected) throw InvalidPackageException("Checksum mismatch for $path")
        }
        val unexpected =
            staging
                .walkTopDown()
                .filter { it.isFile }
                .map { it.relativeTo(staging).invariantSeparatorsPath }
                .filterNot { it in metaFiles || it in course.manifest.files }
                .toList()
        if (unexpected.isNotEmpty()) throw InvalidPackageException("Unlisted files: ${unexpected.joinToString()}")
        return course
    }

    companion object {
        const val MANIFEST = "manifest.json"
        const val CUES = "cues.json"
        const val SIGNATURE = "signature.ed25519"
        private val metaFiles = setOf(MANIFEST, CUES, SIGNATURE)

        fun sha256(
            file: File,
            checkActive: () -> Unit = {},
        ): String {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    checkActive()
                    val read = input.read(buffer)
                    if (read < 0) break
                    digest.update(buffer, 0, read)
                }
            }
            return digest.digest().joinToString("") { "%02x".format(it) }
        }
    }
}

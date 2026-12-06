package de.harrybin.carlearn.core.data

import de.harrybin.carlearn.core.model.Course
import de.harrybin.carlearn.core.model.InvalidPackageException
import de.harrybin.carlearn.core.model.ManifestParser
import java.io.File
import java.io.InputStream
import java.security.MessageDigest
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

    fun import(input: InputStream): Course {
        coursesDir.mkdirs()
        val staging = File(coursesDir, ".staging-${System.nanoTime()}")
        try {
            extract(input, staging)
            val course = verify(staging)
            val target = File(coursesDir, course.id)
            if (target.exists()) target.deleteRecursively()
            if (!staging.renameTo(target)) {
                staging.copyRecursively(target, overwrite = true)
            }
            return course
        } finally {
            if (staging.exists()) staging.deleteRecursively()
        }
    }

    private fun extract(
        input: InputStream,
        staging: File,
    ) {
        staging.mkdirs()
        val stagingCanonical = staging.canonicalFile
        var entries = 0
        var total = 0L
        val seen = mutableSetOf<String>()
        ZipInputStream(input).use { zip ->
            while (true) {
                val entry = zip.nextEntry ?: break
                if (entry.isDirectory) continue
                if (++entries > limits.maxEntries) throw InvalidPackageException("Too many entries")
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

    private fun verify(staging: File): Course {
        val manifest = File(staging, MANIFEST)
        val cues = File(staging, CUES)
        if (!manifest.isFile || !cues.isFile) throw InvalidPackageException("manifest.json or cues.json missing")
        val course = ManifestParser.parse(manifest.readText(), cues.readText())
        course.manifest.files.forEach { (path, expected) ->
            val file = File(staging, path)
            if (!file.isFile) throw InvalidPackageException("Missing file $path")
            if (sha256(file) != expected) throw InvalidPackageException("Checksum mismatch for $path")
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

        fun sha256(file: File): String {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read < 0) break
                    digest.update(buffer, 0, read)
                }
            }
            return digest.digest().joinToString("") { "%02x".format(it) }
        }
    }
}

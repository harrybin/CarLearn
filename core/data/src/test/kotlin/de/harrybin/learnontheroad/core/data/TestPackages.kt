package de.harrybin.learnontheroad.core.data

import de.harrybin.learnontheroad.core.model.Chapter
import de.harrybin.learnontheroad.core.model.CourseManifest
import de.harrybin.learnontheroad.core.model.Cue
import de.harrybin.learnontheroad.core.model.CueSheet
import de.harrybin.learnontheroad.core.model.Segment
import de.harrybin.learnontheroad.core.model.Source
import de.harrybin.learnontheroad.core.model.Visual
import de.harrybin.learnontheroad.core.model.VisualKind
import kotlinx.serialization.json.Json
import org.bouncycastle.crypto.params.Ed25519PrivateKeyParameters
import org.bouncycastle.crypto.signers.Ed25519Signer
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.util.Base64
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** Builds in-memory `.clpkg` archives for tests. */
object TestPackages {
    private val privateKey = Ed25519PrivateKeyParameters(ByteArray(32) { it.toByte() }, 0)
    val publicKey: ByteArray = privateKey.generatePublicKey().encoded
    val audio = ByteArray(2048) { (it % 251).toByte() }
    val image = byteArrayOf(0x89.toByte(), 0x50, 0x4e, 0x47, 1, 2, 3)

    fun sha(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    fun manifest(
        id: String = "ab730",
        files: Map<String, ByteArray> = defaultFiles(),
    ) = CourseManifest(
        formatVersion = 1,
        id = id,
        title = "AB-730",
        version = "1.0.0",
        source = Source("https://learn.microsoft.com/x"),
        chapters =
            listOf(
                Chapter("c1", "Kapitel 1", "chapters/c1.mp3", 10_000, listOf(Segment("s1", "Text", 0, 10_000))),
            ),
        visuals = listOf(Visual("v1", VisualKind.DIAGRAM, "Bild", "visuals/v1.png", "visuals/v1_drive.png", segmentIds = listOf("s1"))),
        files = files.mapValues { sha(it.value) },
    )

    fun defaultFiles() = mapOf("chapters/c1.mp3" to audio, "visuals/v1.png" to image, "visuals/v1_drive.png" to image)

    val cues = CueSheet(mapOf("c1" to listOf(Cue("v1", 0, 10_000))))

    fun zip(entries: Map<String, ByteArray>): ByteArray {
        val bytes = ByteArrayOutputStream()
        ZipOutputStream(bytes).use { zip ->
            entries.forEach { (name, data) ->
                zip.putNextEntry(ZipEntry(name))
                zip.write(data)
                zip.closeEntry()
            }
        }
        return bytes.toByteArray()
    }

    fun validPackage(
        id: String = "ab730",
        extra: Map<String, ByteArray> = emptyMap(),
        manifest: CourseManifest = manifest(id),
    ): ByteArray {
        val cueBytes = Json.encodeToString(CueSheet.serializer(), cues).toByteArray()
        val manifestBytes =
            Json
                .encodeToString(
                    CourseManifest.serializer(),
                    manifest.copy(files = manifest.files + ("cues.json" to sha(cueBytes))),
                ).toByteArray()
        return zip(
            mapOf(
                "manifest.json" to manifestBytes,
                "cues.json" to cueBytes,
                "signature.ed25519" to sign(manifestBytes),
            ) + defaultFiles() + extra,
        )
    }

    fun sign(manifest: ByteArray): ByteArray {
        val digest = MessageDigest.getInstance("SHA-256").digest(manifest)
        val signature =
            Ed25519Signer().run {
                init(true, privateKey)
                update(digest, 0, digest.size)
                generateSignature()
            }
        return Base64.getEncoder().encode(signature)
    }
}

package de.harrybin.carlearn.core.data

import de.harrybin.carlearn.core.model.Chapter
import de.harrybin.carlearn.core.model.CourseManifest
import de.harrybin.carlearn.core.model.Cue
import de.harrybin.carlearn.core.model.CueSheet
import de.harrybin.carlearn.core.model.Segment
import de.harrybin.carlearn.core.model.Source
import de.harrybin.carlearn.core.model.Visual
import de.harrybin.carlearn.core.model.VisualKind
import kotlinx.serialization.json.Json
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** Builds in-memory `.clpkg` archives for tests. */
object TestPackages {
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
    ): ByteArray =
        zip(
            mapOf(
                "manifest.json" to Json.encodeToString(CourseManifest.serializer(), manifest).toByteArray(),
                "cues.json" to Json.encodeToString(CueSheet.serializer(), cues).toByteArray(),
            ) + defaultFiles() + extra,
        )
}

package de.harrybin.learnontheroad.core.data

import de.harrybin.learnontheroad.core.model.CourseManifest
import de.harrybin.learnontheroad.core.model.InvalidPackageException
import kotlinx.serialization.json.Json
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.api.io.TempDir
import java.io.File
import java.util.zip.ZipInputStream

class PackageImporterTest {
    @TempDir
    lateinit var dir: File

    private fun importer(limits: PackageImporter.Limits = PackageImporter.Limits()) = PackageImporter(dir, limits)

    @Test
    fun `imports the bundled AB-730 sample package`() {
        val sample = File("../../app/src/main/assets/packages/ab730.clpkg")
        assertTrue(sample.isFile, "Sample package missing; run tools/sample/generate.py")
        val course = sample.inputStream().use { importer().importBundledSample(it) }
        assertEquals("ab730", course.id)
        assertEquals(4, course.manifest.chapters.size)
        course.manifest.chapters.forEach { chapter ->
            assertTrue(course.cues.forChapter(chapter.id).isNotEmpty(), "No cues for ${chapter.id}")
            assertTrue(File(dir, "ab730/${chapter.audio}").length() > 0)
        }
    }

    private fun assertNoLeftovers() {
        assertTrue(dir.listFiles().orEmpty().none { it.name.startsWith(".staging") })
    }

    private fun signedEntries(): Map<String, ByteArray> {
        val entries = mutableMapOf<String, ByteArray>()
        ZipInputStream(TestPackages.validPackage().inputStream()).use { zip ->
            while (true) {
                val entry = zip.nextEntry ?: break
                entries[entry.name] = zip.readBytes()
            }
        }
        return entries
    }

    @Test
    fun `rejects unsigned user package including historical sample`() {
        val sample = File("../../app/src/main/assets/packages/ab730.clpkg")
        assertThrows<InvalidPackageException> { sample.inputStream().use { importer().import(it, TestPackages.publicKey) } }
        assertNoLeftovers()
    }

    @Test
    fun `rejects signatures from another Studio and malformed signatures`() {
        assertThrows<InvalidPackageException> { importer().import(TestPackages.validPackage().inputStream(), ByteArray(32)) }
        val entries = signedEntries() + ("signature.ed25519" to "invalid base64".toByteArray())
        assertThrows<InvalidPackageException> { importer().import(TestPackages.zip(entries).inputStream(), TestPackages.publicKey) }
        assertNoLeftovers()
    }

    @Test
    fun `rejects modified manifest and modified cues`() {
        val entries = signedEntries()
        val manifest = entries.getValue("manifest.json").toString(Charsets.UTF_8).replace("AB-730", "Modified")
        assertThrows<InvalidPackageException> {
            importer().import(TestPackages.zip(entries + ("manifest.json" to manifest.toByteArray())).inputStream(), TestPackages.publicKey)
        }
        val cues = entries.getValue("cues.json").toString(Charsets.UTF_8).replace("10000", "9999")
        assertThrows<InvalidPackageException> {
            importer().import(TestPackages.zip(entries + ("cues.json" to cues.toByteArray())).inputStream(), TestPackages.publicKey)
        }
        assertNoLeftovers()
    }

    @Test
    fun `rejects correctly signed manifest that does not bind cues`() {
        val entries = signedEntries()
        val manifest = Json.decodeFromString<CourseManifest>(entries.getValue("manifest.json").toString(Charsets.UTF_8))
        val bytes = Json.encodeToString(CourseManifest.serializer(), manifest.copy(files = manifest.files - "cues.json")).toByteArray()
        val pkg = TestPackages.zip(entries + mapOf("manifest.json" to bytes, "signature.ed25519" to TestPackages.sign(bytes)))
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream(), TestPackages.publicKey) }
        assertNoLeftovers()
    }

    @Test
    fun `failed verification preserves previous installed course`() {
        importer().import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        assertThrows<InvalidPackageException> { importer().import(TestPackages.validPackage().inputStream(), ByteArray(32)) }
        assertTrue(File(dir, "ab730/manifest.json").isFile)
        assertNoLeftovers()
    }

    @Test
    fun `cancellation leaves installed course untouched and removes staging`() {
        importer().import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        assertThrows<kotlinx.coroutines.CancellationException> {
            importer().import(TestPackages.validPackage().inputStream(), TestPackages.publicKey) {
                throw kotlinx.coroutines.CancellationException("cancelled")
            }
        }
        assertTrue(File(dir, "ab730/manifest.json").isFile)
        assertNoLeftovers()
    }

    @Test
    fun `rejects directory entries instead of inflating uncounted directory data`() {
        val pkg = TestPackages.validPackage(extra = mapOf("chapters/" to ByteArray(1000)))
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream(), TestPackages.publicKey) }
        assertNoLeftovers()
    }

    @Test
    fun `imports a valid package into its course directory`() {
        val course = importer().import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        assertEquals("ab730", course.id)
        assertTrue(File(dir, "ab730/chapters/c1.mp3").isFile)
        assertTrue(File(dir, "ab730/manifest.json").isFile)
        assertNoLeftovers()
    }

    @Test
    fun `reimport replaces existing course`() {
        importer().import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        File(dir, "ab730/stale.txt").writeText("x")
        importer().import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        assertFalse(File(dir, "ab730/stale.txt").exists())
    }

    @Test
    fun `rejects zip slip entries`() {
        val evil = TestPackages.validPackage(extra = mapOf("../evil.png" to TestPackages.image))
        assertThrows<InvalidPackageException> { importer().import(evil.inputStream(), TestPackages.publicKey) }
        assertFalse(File(dir.parentFile, "evil.png").exists())
        assertNoLeftovers()
    }

    @Test
    fun `rejects disallowed file types`() {
        val pkg = TestPackages.validPackage(extra = mapOf("visuals/x.html" to "<script>".toByteArray()))
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream(), TestPackages.publicKey) }
    }

    @Test
    fun `rejects unlisted media files`() {
        val pkg = TestPackages.validPackage(extra = mapOf("visuals/extra.png" to TestPackages.image))
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream(), TestPackages.publicKey) }
    }

    @Test
    fun `rejects checksum mismatch`() {
        val manifest =
            TestPackages.manifest().let { m -> m.copy(files = m.files + ("chapters/c1.mp3" to "0".repeat(64))) }
        assertThrows<InvalidPackageException> {
            importer().import(TestPackages.validPackage(manifest = manifest).inputStream(), TestPackages.publicKey)
        }
    }

    @Test
    fun `rejects missing listed file`() {
        val manifest =
            TestPackages.manifest().let { m ->
                m.copy(files = m.files + ("visuals/missing.png" to "0".repeat(64)))
            }
        assertThrows<InvalidPackageException> {
            importer().import(TestPackages.validPackage(manifest = manifest).inputStream(), TestPackages.publicKey)
        }
    }

    @Test
    fun `rejects package without manifest`() {
        val pkg = TestPackages.zip(TestPackages.defaultFiles())
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream(), TestPackages.publicKey) }
    }

    @Test
    fun `enforces entry count limit`() {
        assertThrows<InvalidPackageException> {
            importer(PackageImporter.Limits(maxEntries = 2)).import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        }
    }

    @Test
    fun `enforces entry size limit while inflating`() {
        val pkg = TestPackages.validPackage()
        assertThrows<InvalidPackageException> {
            importer(PackageImporter.Limits(maxEntryBytes = 100)).import(pkg.inputStream(), TestPackages.publicKey)
        }
        assertNoLeftovers()
    }

    @Test
    fun `enforces total size limit`() {
        assertThrows<InvalidPackageException> {
            importer(
                PackageImporter.Limits(maxTotalBytes = 1_000),
            ).import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        }
    }

    @Test
    fun `enforces json size limit`() {
        assertThrows<InvalidPackageException> {
            importer(PackageImporter.Limits(maxJsonBytes = 10)).import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        }
    }
}

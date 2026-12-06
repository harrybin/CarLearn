package de.harrybin.carlearn.core.data

import de.harrybin.carlearn.core.model.InvalidPackageException
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.api.io.TempDir
import java.io.File

class PackageImporterTest {
    @TempDir
    lateinit var dir: File

    private fun importer(limits: PackageImporter.Limits = PackageImporter.Limits()) = PackageImporter(dir, limits)

    @Test
    fun `imports the bundled AB-730 sample package`() {
        val sample = File("../../app/src/main/assets/packages/ab730.clpkg")
        assertTrue(sample.isFile, "Sample package missing; run tools/sample/generate.py")
        val course = sample.inputStream().use { importer().import(it) }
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

    @Test
    fun `imports a valid package into its course directory`() {
        val course = importer().import(TestPackages.validPackage().inputStream())
        assertEquals("ab730", course.id)
        assertTrue(File(dir, "ab730/chapters/c1.mp3").isFile)
        assertTrue(File(dir, "ab730/manifest.json").isFile)
        assertNoLeftovers()
    }

    @Test
    fun `reimport replaces existing course`() {
        importer().import(TestPackages.validPackage().inputStream())
        File(dir, "ab730/stale.txt").writeText("x")
        importer().import(TestPackages.validPackage().inputStream())
        assertFalse(File(dir, "ab730/stale.txt").exists())
    }

    @Test
    fun `rejects zip slip entries`() {
        val evil = TestPackages.validPackage(extra = mapOf("../evil.png" to TestPackages.image))
        assertThrows<InvalidPackageException> { importer().import(evil.inputStream()) }
        assertFalse(File(dir.parentFile, "evil.png").exists())
        assertNoLeftovers()
    }

    @Test
    fun `rejects disallowed file types`() {
        val pkg = TestPackages.validPackage(extra = mapOf("visuals/x.html" to "<script>".toByteArray()))
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream()) }
    }

    @Test
    fun `rejects unlisted media files`() {
        val pkg = TestPackages.validPackage(extra = mapOf("visuals/extra.png" to TestPackages.image))
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream()) }
    }

    @Test
    fun `rejects checksum mismatch`() {
        val manifest =
            TestPackages.manifest().let { m -> m.copy(files = m.files + ("chapters/c1.mp3" to "0".repeat(64))) }
        assertThrows<InvalidPackageException> { importer().import(TestPackages.validPackage(manifest = manifest).inputStream()) }
    }

    @Test
    fun `rejects missing listed file`() {
        val manifest =
            TestPackages.manifest().let { m ->
                m.copy(files = m.files + ("visuals/missing.png" to "0".repeat(64)))
            }
        assertThrows<InvalidPackageException> { importer().import(TestPackages.validPackage(manifest = manifest).inputStream()) }
    }

    @Test
    fun `rejects package without manifest`() {
        val pkg = TestPackages.zip(TestPackages.defaultFiles())
        assertThrows<InvalidPackageException> { importer().import(pkg.inputStream()) }
    }

    @Test
    fun `enforces entry count limit`() {
        assertThrows<InvalidPackageException> {
            importer(PackageImporter.Limits(maxEntries = 2)).import(TestPackages.validPackage().inputStream())
        }
    }

    @Test
    fun `enforces entry size limit while inflating`() {
        val pkg = TestPackages.validPackage()
        assertThrows<InvalidPackageException> {
            importer(PackageImporter.Limits(maxEntryBytes = 100)).import(pkg.inputStream())
        }
        assertNoLeftovers()
    }

    @Test
    fun `enforces total size limit`() {
        assertThrows<InvalidPackageException> {
            importer(PackageImporter.Limits(maxTotalBytes = 1_000)).import(TestPackages.validPackage().inputStream())
        }
    }

    @Test
    fun `enforces json size limit`() {
        assertThrows<InvalidPackageException> {
            importer(PackageImporter.Limits(maxJsonBytes = 10)).import(TestPackages.validPackage().inputStream())
        }
    }
}

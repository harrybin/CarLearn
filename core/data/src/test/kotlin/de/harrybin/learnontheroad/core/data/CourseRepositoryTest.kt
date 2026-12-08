package de.harrybin.learnontheroad.core.data

import app.cash.turbine.test
import kotlinx.coroutines.test.runTest
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.io.TempDir
import java.io.File

class CourseRepositoryTest {
    @TempDir
    lateinit var dir: File

    @Test
    fun `import publishes course and resolves listed files only`() =
        runTest {
            val repo = CourseRepository(dir)
            repo.courses.test {
                assertTrue(awaitItem().isEmpty())
                repo.import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
                assertEquals(listOf("ab730"), awaitItem().map { it.id })
            }
            assertTrue(repo.isInstalled("ab730"))
            assertNotNull(repo.resolve("ab730", "chapters/c1.mp3"))
            assertNull(repo.resolve("ab730", "manifest.json"))
            assertNull(repo.resolve("ab730", "../ab730/chapters/c1.mp3"))
            assertNull(repo.resolve("other", "chapters/c1.mp3"))
        }

    @Test
    fun `refresh skips broken packages and reports them`() {
        File(dir, "broken").mkdirs()
        File(dir, "broken/manifest.json").writeText("{}")
        File(dir, ".staging-1").mkdirs()
        val repo = CourseRepository(dir)
        PackageImporter(dir).import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        val courses = repo.refresh()
        assertEquals(listOf("ab730"), courses.map { it.id })
        assertTrue("broken" in repo.loadErrors)
        assertFalse(".staging-1" in repo.loadErrors)
    }

    @Test
    fun `delete removes course`() {
        val repo = CourseRepository(dir)
        repo.import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        assertTrue(repo.delete("ab730"))
        assertNull(repo.course("ab730"))
        assertFalse(File(dir, "ab730").exists())
        assertTrue(File(dir, ".sample-removed").isFile, "deleted bundled sample must not be reinstalled")
        assertTrue(repo.refresh().isEmpty())
        assertFalse(repo.delete("unknown"))
        assertFalse(repo.delete("../${dir.name}"))
        assertTrue(dir.isDirectory)
    }

    @Test
    fun `resolve returns null when listed file was removed from disk`() {
        val repo = CourseRepository(dir)
        repo.import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        File(dir, "ab730/visuals/v1.png").delete()
        assertNull(repo.resolve("ab730", "visuals/v1.png"))
    }

    @Test
    fun `refresh restores course if process died between replacement renames`() {
        val repo = CourseRepository(dir)
        repo.import(TestPackages.validPackage().inputStream(), TestPackages.publicKey)
        assertTrue(File(dir, "ab730").renameTo(File(dir, ".backup-ab730")))
        assertEquals(listOf("ab730"), CourseRepository(dir).refresh().map { it.id })
        assertFalse(File(dir, ".backup-ab730").exists())
    }
}

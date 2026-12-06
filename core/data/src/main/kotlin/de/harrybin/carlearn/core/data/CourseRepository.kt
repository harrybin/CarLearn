package de.harrybin.carlearn.core.data

import android.content.res.AssetManager
import de.harrybin.carlearn.core.model.Course
import de.harrybin.carlearn.core.model.ManifestParser
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.File
import java.io.InputStream

/**
 * File-based course store: every installed course lives in `<coursesDir>/<courseId>/`.
 * (Room-backed metadata follows in M3; the package directory stays the source of truth for media.)
 */
class CourseRepository(
    private val coursesDir: File,
    private val importer: PackageImporter = PackageImporter(coursesDir),
) {
    private val _courses = MutableStateFlow<List<Course>>(emptyList())
    val courses: StateFlow<List<Course>> = _courses.asStateFlow()

    /** Errors of packages that could not be loaded, keyed by directory name. */
    var loadErrors: Map<String, String> = emptyMap()
        private set

    @Synchronized
    fun refresh(): List<Course> {
        coursesDir.listFiles().orEmpty().filter { it.isDirectory && it.name.startsWith(".backup-") }.forEach { backup ->
            val target = File(coursesDir, backup.name.removePrefix(".backup-"))
            if (!target.exists()) check(backup.renameTo(target)) { "Kurswiederherstellung fehlgeschlagen" }
            if (backup.exists()) backup.deleteRecursively()
        }
        val errors = mutableMapOf<String, String>()
        val loaded =
            coursesDir
                .listFiles()
                .orEmpty()
                .filter { it.isDirectory && !it.name.startsWith(".") }
                .sortedBy { it.name }
                .mapNotNull { dir ->
                    runCatching {
                        ManifestParser.parse(
                            File(dir, PackageImporter.MANIFEST).readText(),
                            File(dir, PackageImporter.CUES).readText(),
                        )
                    }.onFailure { errors[dir.name] = it.message ?: it.javaClass.simpleName }
                        .getOrNull()
                }
        loadErrors = errors
        _courses.value = loaded
        return loaded
    }

    fun course(id: String): Course? = _courses.value.firstOrNull { it.id == id }

    fun isInstalled(id: String): Boolean = File(File(coursesDir, id), PackageImporter.MANIFEST).isFile

    @Synchronized
    fun import(
        input: InputStream,
        trustedPublicKey: ByteArray,
        checkActive: () -> Unit = {},
    ): Course {
        val course = importer.import(input, trustedPublicKey, checkActive)
        refresh()
        return course
    }

    @Synchronized
    fun installBundledSample(assets: AssetManager) {
        if (!isInstalled("ab730")) {
            assets.open("packages/ab730.clpkg").use { importer.importBundledSample(it) }
            refresh()
        }
    }

    @Synchronized
    fun delete(id: String) {
        if (course(id) != null) File(coursesDir, id).deleteRecursively()
        refresh()
    }

    /**
     * Resolves a package-relative [path] of an installed course to a file, or null when the
     * path is not part of that course's manifest (prevents path traversal by callers).
     */
    fun resolve(
        courseId: String,
        path: String,
    ): File? {
        val course = course(courseId) ?: return null
        if (path !in course.manifest.files) return null
        val file = File(File(coursesDir, courseId), path)
        return file.takeIf { it.isFile }
    }
}

package de.harrybin.learnontheroad.core.playback

import android.content.Context
import de.harrybin.learnontheroad.core.data.CourseRepository
import de.harrybin.learnontheroad.core.data.ListeningStore
import java.io.File

/**
 * Process-wide singletons shared by the phone UI, the playback service and the artwork provider.
 * Bundled sample packages (`.clpkg` files in `assets/packages`) are installed on first access.
 */
class LearnOnTheRoadGraph private constructor(
    context: Context,
) {
    val repository = CourseRepository(File(context.filesDir, "courses"))
    val listening = ListeningStore(File(context.filesDir, "state/listening.json"))
    val artworkAuthority = "${context.packageName}.artwork"

    init {
        installBundledPackages(context)
        repository.refresh()
    }

    private fun installBundledPackages(context: Context) {
        runCatching { repository.installBundledSample(context.assets) }
    }

    /** Deletes a course with its files, positions and bookmarks; the playback service stops it if it is playing. */
    fun deleteCourse(courseId: String): Boolean {
        val deleted = repository.delete(courseId)
        listening.removeCourse(courseId)
        return deleted
    }

    companion object {
        @Volatile
        private var instance: LearnOnTheRoadGraph? = null

        fun get(context: Context): LearnOnTheRoadGraph =
            instance ?: synchronized(this) {
                instance ?: LearnOnTheRoadGraph(context.applicationContext).also { instance = it }
            }
    }
}

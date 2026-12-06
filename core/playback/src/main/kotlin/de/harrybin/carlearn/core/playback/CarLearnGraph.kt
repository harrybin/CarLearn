package de.harrybin.carlearn.core.playback

import android.content.Context
import de.harrybin.carlearn.core.data.CourseRepository
import de.harrybin.carlearn.core.data.ListeningStore
import java.io.File

/**
 * Process-wide singletons shared by the phone UI, the playback service and the artwork provider.
 * Bundled sample packages (`.clpkg` files in `assets/packages`) are installed on first access.
 */
class CarLearnGraph private constructor(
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
        val assets = context.assets
        val names = assets.list(BUNDLED_DIR).orEmpty().filter { it.endsWith(".clpkg") }
        names.forEach { name ->
            val id = name.removeSuffix(".clpkg")
            if (!repository.isInstalled(id)) {
                runCatching { assets.open("$BUNDLED_DIR/$name").use(repository::import) }
            }
        }
    }

    companion object {
        private const val BUNDLED_DIR = "packages"

        @Volatile
        private var instance: CarLearnGraph? = null

        fun get(context: Context): CarLearnGraph =
            instance ?: synchronized(this) {
                instance ?: CarLearnGraph(context.applicationContext).also { instance = it }
            }
    }
}

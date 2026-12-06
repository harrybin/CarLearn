package de.harrybin.carlearn

import android.app.Application
import de.harrybin.carlearn.core.hermes.AndroidHermesStore
import de.harrybin.carlearn.core.hermes.HermesController
import de.harrybin.carlearn.core.hermes.HermesRepository
import de.harrybin.carlearn.core.playback.CarLearnGraph
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import java.io.File

class CarLearnApplication : Application() {
    val appScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    @Volatile
    private var hermes: HermesController? = null

    override fun onCreate() {
        super.onCreate()
        // Install bundled sample packages off the main thread.
        appScope.launch(Dispatchers.IO) { CarLearnGraph.get(this@CarLearnApplication) }
    }

    /** App-wide so a running Hermes build keeps being polled across configuration changes. */
    fun hermes(graph: CarLearnGraph): HermesController =
        hermes ?: synchronized(this) {
            hermes ?: HermesController(
                HermesRepository(AndroidHermesStore(this), graph.repository, File(cacheDir, "hermes")),
                appScope,
            ).also { hermes = it }
        }
}

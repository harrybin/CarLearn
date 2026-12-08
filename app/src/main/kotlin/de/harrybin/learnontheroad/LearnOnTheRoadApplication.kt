package de.harrybin.learnontheroad

import android.app.Application
import android.content.Context
import androidx.work.Configuration
import androidx.work.ListenableWorker
import androidx.work.WorkerFactory
import androidx.work.WorkerParameters
import de.harrybin.learnontheroad.core.hermes.AndroidHermesStore
import de.harrybin.learnontheroad.core.hermes.HermesController
import de.harrybin.learnontheroad.core.hermes.HermesRepository
import de.harrybin.learnontheroad.core.playback.LearnOnTheRoadGraph
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import java.io.File

class LearnOnTheRoadApplication :
    Application(),
    Configuration.Provider {
    override val workManagerConfiguration: Configuration
        get() =
            Configuration
                .Builder()
                .setWorkerFactory(
                    object : WorkerFactory() {
                        override fun createWorker(
                            appContext: Context,
                            workerClassName: String,
                            workerParameters: WorkerParameters,
                        ): ListenableWorker? =
                            if (workerClassName == "de.harrybin.carlearn.StudioWorker") {
                                StudioWorker(appContext, workerParameters)
                            } else {
                                null
                            }
                    },
                ).build()

    val appScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    @Volatile
    private var hermes: HermesController? = null

    override fun onCreate() {
        super.onCreate()
        // Install bundled sample packages off the main thread.
        appScope.launch(Dispatchers.IO) { LearnOnTheRoadGraph.get(this@LearnOnTheRoadApplication) }
    }

    /** App-wide so a running Hermes build keeps being polled across configuration changes. */
    fun hermes(graph: LearnOnTheRoadGraph): HermesController =
        hermes ?: synchronized(this) {
            hermes ?: HermesController(
                HermesRepository(AndroidHermesStore(this), graph.repository, File(cacheDir, "hermes")),
                appScope,
            ).also { hermes = it }
        }
}

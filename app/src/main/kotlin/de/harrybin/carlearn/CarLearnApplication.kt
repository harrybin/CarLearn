package de.harrybin.carlearn

import android.app.Application
import de.harrybin.carlearn.core.playback.CarLearnGraph
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

class CarLearnApplication : Application() {
    val appScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    override fun onCreate() {
        super.onCreate()
        // Install bundled sample packages off the main thread.
        appScope.launch(Dispatchers.IO) { CarLearnGraph.get(this@CarLearnApplication) }
    }
}

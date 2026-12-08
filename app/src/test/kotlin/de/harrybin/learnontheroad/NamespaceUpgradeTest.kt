package de.harrybin.learnontheroad

import android.app.Application
import androidx.work.WorkerParameters
import io.mockk.mockk
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
class NamespaceUpgradeTest {
    @Test
    fun queuedStudioWorkSurvivesNamespaceRename() {
        val factory = LearnOnTheRoadApplication().workManagerConfiguration.workerFactory
        val context = RuntimeEnvironment.getApplication()
        val parameters = mockk<WorkerParameters>(relaxed = true)

        val worker = factory.createWorkerWithDefaultFallback(context, "de.harrybin.carlearn.StudioWorker", parameters)

        assertNotNull(worker)
        assertTrue(worker is StudioWorker)
        assertNotNull(factory.createWorkerWithDefaultFallback(context, StudioWorker::class.java.name, parameters))
        assertNull(factory.createWorker(context, "unrelated.Worker", parameters))
    }
}

package de.harrybin.carlearn

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import androidx.work.CoroutineWorker
import androidx.work.ForegroundInfo
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import de.harrybin.carlearn.core.playback.CarLearnGraph
import de.harrybin.carlearn.core.studio.OutboxPackage
import de.harrybin.carlearn.core.studio.PairingStore
import de.harrybin.carlearn.core.studio.PinnedStudioClient
import de.harrybin.carlearn.core.studio.StudioHttpException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException

class StudioWorker(
    context: Context,
    parameters: WorkerParameters,
) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val store = PairingStore(applicationContext)
        val download = File(applicationContext.filesDir, "studio-download-$id.clpkg")
        val sourceName = inputData.getString("file")
        val source =
            sourceName?.let {
                require(Regex("incoming-[A-Za-z0-9-]+\\.clpkg").matches(it))
                File(applicationContext.filesDir, it)
            }
        var needsNewJob = false
        var networkOperation = false
        try {
            val studio = withContext(Dispatchers.IO) { store.load() } ?: error("Bitte zuerst mit CarLearn Studio koppeln")
            require(studio.pairing.certSha256 == inputData.getString("fingerprint")) {
                "Studio wurde neu gekoppelt. Auftrag bitte erneut starten."
            }
            require(
                java.util.Base64
                    .getEncoder()
                    .encodeToString(studio.publicKey) == inputData.getString("publicKey"),
            ) {
                "Studio-Signaturschlüssel geändert. Auftrag bitte erneut starten."
            }
            showStatus(notification("Auftrag wird vorbereitet", null))
            val graph = withContext(Dispatchers.IO) { CarLearnGraph.get(applicationContext) }
            if (source != null) {
                report("Signiertes Lernpaket wird geprüft", null)
                withContext(Dispatchers.IO) {
                    val context = currentCoroutineContext()
                    source.inputStream().use { graph.repository.import(it, studio.publicKey, context::ensureActive) }
                }
            } else if (inputData.getString("outboxId") != null) {
                val entry =
                    OutboxPackage(
                        id = inputData.getString("outboxId")!!,
                        title = inputData.getString("title").orEmpty(),
                        examCode = "",
                        language = "",
                        chapterCount = 0,
                        durationMs = 0,
                        sha256 = inputData.getString("sha256") ?: error("Prüfsumme fehlt"),
                        sizeBytes = inputData.getLong("sizeBytes", -1),
                    )
                val client = PinnedStudioClient(studio.pairing)
                networkOperation = true
                report("„${entry.title}“ wird vom PC übertragen", null)
                client.download(entry.id, download)
                networkOperation = false
                report("Prüfsumme und Signatur werden geprüft", null)
                withContext(Dispatchers.IO) {
                    PinnedStudioClient.verifyOutboxFile(download, entry)
                    val context = currentCoroutineContext()
                    download.inputStream().use { graph.repository.import(it, studio.publicKey, context::ensureActive) }
                }
                try {
                    client.received(entry.id)
                } catch (error: IOException) {
                    // The course is imported; the PC simply keeps offering it until a later confirmation succeeds.
                    android.util.Log.w("StudioWorker", "Outbox confirmation failed", error)
                }
                return Result.success(workDataOf("message" to "„${entry.title}“ vom PC ist in der Bibliothek"))
            } else {
                networkOperation = true
                val client = PinnedStudioClient(studio.pairing)
                val jobId =
                    inputData.getString("jobId") ?: withContext(Dispatchers.IO) { store.jobId(id.toString()) }
                        ?: client
                            .submit(
                                inputData.getString("url") ?: error("URL fehlt"),
                                inputData.getString("language") ?: error("Sprache fehlt"),
                                inputData.getString("model"),
                                inputData.getString("submissionId") ?: id.toString(),
                                inputData.getString("instructions"),
                            ).also { withContext(Dispatchers.IO) { store.saveJobId(id.toString(), it) } }
                val deadline = System.nanoTime() + 8L * 60 * 1_000_000_000
                while (true) {
                    val job = client.job(jobId)
                    report(job.message.ifBlank { if (job.status == "queued") "Wartet im Studio" else "Studio arbeitet" }, job.progress)
                    when (job.status) {
                        "failed" -> {
                            needsNewJob = true
                            error(job.message.ifBlank { "Erzeugung im Studio fehlgeschlagen" })
                        }
                        "completed" -> {
                            require(job.packageReady) { "Studio meldet kein fertiges Lernpaket" }
                            break
                        }
                    }
                    if (System.nanoTime() >= deadline) return Result.retry()
                    delay(3_000)
                }
                report("Lernpaket wird heruntergeladen", null)
                client.download(jobId, download)
                networkOperation = false
                report("Signatur und Prüfsummen werden geprüft", null)
                withContext(Dispatchers.IO) {
                    val context = currentCoroutineContext()
                    download.inputStream().use { graph.repository.import(it, studio.publicKey, context::ensureActive) }
                }
            }
            source?.delete()
            return Result.success(workDataOf("message" to "Lernpaket ist in der Bibliothek"))
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            val recoverable =
                error is IOException &&
                    error !is javax.net.ssl.SSLException &&
                    (error !is StudioHttpException || error.status >= 500 || error.status == 429)
            if (recoverable && networkOperation) {
                report("Studio nicht erreichbar. Automatischer Wiederholungsversuch; PC und WLAN prüfen.", null)
                return Result.retry()
            }
            source?.delete()
            return Result.failure(
                workDataOf(
                    "message" to safeError(error),
                    "newJob" to (needsNewJob || error is StudioHttpException && error.status == 404),
                ),
            )
        } finally {
            download.delete()
        }
    }

    private suspend fun report(
        message: String,
        progress: Float?,
    ) {
        setProgress(workDataOf("message" to message, "progress" to (progress ?: -1f)))
        showStatus(notification(message, progress))
    }

    // Android 12+ forbids starting a foreground service while the app is in the background
    // (e.g. on a WorkManager retry). The job must keep running, so fall back to a plain notification.
    private suspend fun showStatus(info: ForegroundInfo) {
        if (foregroundAllowed) {
            try {
                setForeground(info)
                return
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: IllegalStateException) {
                foregroundAllowed = false
            }
        }
        val manager = applicationContext.getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT < 33 || manager.areNotificationsEnabled()) {
            manager.notify(info.notificationId, info.notification)
        }
    }

    private var foregroundAllowed = true

    private fun notification(
        message: String,
        progress: Float?,
    ): ForegroundInfo {
        val manager = applicationContext.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Studio-Aufträge", NotificationManager.IMPORTANCE_LOW))
        val open =
            PendingIntent.getActivity(
                applicationContext,
                0,
                Intent(applicationContext, MainActivity::class.java).putExtra("studio", true),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
        val notification =
            Notification
                .Builder(applicationContext, CHANNEL)
                .setSmallIcon(de.harrybin.carlearn.core.designsystem.R.drawable.ic_launcher_monochrome)
                .setContentTitle("CarLearn Studio")
                .setContentText(message.take(500))
                .setContentIntent(open)
                .setOngoing(true)
                .setProgress(100, ((progress ?: 0f) * 100).toInt(), progress == null)
                .build()
        return if (Build.VERSION.SDK_INT >= 29) {
            ForegroundInfo(id.hashCode(), notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } else {
            ForegroundInfo(id.hashCode(), notification)
        }
    }

    companion object {
        private const val CHANNEL = "studio-jobs"

        fun safeError(error: Exception): String =
            when (error) {
                is javax.net.ssl.SSLException -> "Zertifikatprüfung fehlgeschlagen. Pairing-Code im Studio prüfen und neu koppeln."
                is StudioHttpException ->
                    if (error.status == 401 ||
                        error.status == 403
                    ) {
                        "Studio-Zugang abgelehnt. Bitte neu koppeln."
                    } else {
                        error.message.orEmpty()
                    }
                is de.harrybin.carlearn.core.model.InvalidPackageException -> "Ungültiges Lernpaket: ${error.message}"
                is IllegalArgumentException, is IllegalStateException -> error.message ?: "Ungültige Eingabe"
                is IOException -> "Datei konnte nicht gelesen oder gespeichert werden. Bitte freien Speicher und Datei prüfen."
                else -> "Vorgang fehlgeschlagen. Studio, WLAN und Datei prüfen."
            }.take(500)
    }
}

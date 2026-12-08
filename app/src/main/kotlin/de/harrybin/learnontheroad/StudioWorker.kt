package de.harrybin.learnontheroad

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
import de.harrybin.learnontheroad.core.designsystem.resolve
import de.harrybin.learnontheroad.core.model.InvalidPackageException
import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.model.UserFacing
import de.harrybin.learnontheroad.core.model.requireUser
import de.harrybin.learnontheroad.core.model.userError
import de.harrybin.learnontheroad.core.playback.LearnOnTheRoadGraph
import de.harrybin.learnontheroad.core.studio.OutboxPackage
import de.harrybin.learnontheroad.core.studio.PairingStore
import de.harrybin.learnontheroad.core.studio.PinnedStudioClient
import de.harrybin.learnontheroad.core.studio.StudioHttpException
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
            val studio = withContext(Dispatchers.IO) { store.load() } ?: userError(R.string.studio_pair_first)
            requireUser(studio.pairing.certSha256 == inputData.getString("fingerprint"), R.string.studio_worker_repaired)
            requireUser(
                java.util.Base64
                    .getEncoder()
                    .encodeToString(studio.publicKey) == inputData.getString("publicKey"),
                R.string.studio_worker_key_changed,
            )
            showStatus(notification(text(R.string.studio_worker_preparing), null))
            val graph = withContext(Dispatchers.IO) { LearnOnTheRoadGraph.get(applicationContext) }
            if (source != null) {
                report(text(R.string.studio_worker_checking_signed), null)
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
                        sha256 = inputData.getString("sha256") ?: userError(R.string.studio_worker_checksum_missing),
                        sizeBytes = inputData.getLong("sizeBytes", -1),
                    )
                val client = PinnedStudioClient(studio.pairing)
                networkOperation = true
                report(text(R.string.studio_worker_transferring, entry.title), null)
                client.download(entry.id, download)
                networkOperation = false
                report(text(R.string.studio_worker_checking_checksum_signature), null)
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
                return Result.success(workDataOf("message" to text(R.string.studio_worker_outbox_done, entry.title)))
            } else {
                networkOperation = true
                val client = PinnedStudioClient(studio.pairing)
                val jobId =
                    inputData.getString("jobId") ?: withContext(Dispatchers.IO) { store.jobId(id.toString()) }
                        ?: client
                            .submit(
                                inputData.getString("url") ?: userError(R.string.studio_worker_url_missing),
                                inputData.getString("language") ?: userError(R.string.studio_worker_language_missing),
                                inputData.getString("model"),
                                inputData.getString("submissionId") ?: id.toString(),
                                inputData.getString("instructions"),
                            ).also { withContext(Dispatchers.IO) { store.saveJobId(id.toString(), it) } }
                val deadline = System.nanoTime() + 8L * 60 * 1_000_000_000
                while (true) {
                    val job = client.job(jobId)
                    report(
                        job.message.ifBlank {
                            text(if (job.status == "queued") R.string.studio_worker_queued else R.string.studio_worker_running)
                        },
                        job.progress,
                    )
                    when (job.status) {
                        "failed" -> {
                            needsNewJob = true
                            if (job.message.isBlank()) userError(R.string.studio_worker_failed) else error(job.message)
                        }
                        "completed" -> {
                            requireUser(job.packageReady, R.string.studio_worker_no_package)
                            break
                        }
                    }
                    if (System.nanoTime() >= deadline) return Result.retry()
                    delay(3_000)
                }
                report(text(R.string.studio_worker_downloading), null)
                client.download(jobId, download)
                networkOperation = false
                report(text(R.string.studio_worker_checking_signature_checksums), null)
                withContext(Dispatchers.IO) {
                    val context = currentCoroutineContext()
                    download.inputStream().use { graph.repository.import(it, studio.publicKey, context::ensureActive) }
                }
            }
            source?.delete()
            return Result.success(workDataOf("message" to text(R.string.studio_worker_done)))
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            val recoverable =
                error is IOException &&
                    error !is javax.net.ssl.SSLException &&
                    (error !is StudioHttpException || error.status >= 500 || error.status == 429)
            if (recoverable && networkOperation) {
                report(text(R.string.studio_worker_retrying), null)
                return Result.retry()
            }
            source?.delete()
            return Result.failure(
                workDataOf(
                    "message" to safeError(error).resolve(applicationContext).take(500),
                    "newJob" to (needsNewJob || error is StudioHttpException && error.status == 404),
                ),
            )
        } finally {
            download.delete()
        }
    }

    private fun text(
        id: Int,
        vararg args: Any,
    ): String = applicationContext.getString(id, *args)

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
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, text(R.string.studio_notification_channel), NotificationManager.IMPORTANCE_LOW),
        )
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
                .setSmallIcon(de.harrybin.learnontheroad.core.designsystem.R.drawable.ic_launcher_monochrome)
                .setContentTitle(text(R.string.studio_notification_title))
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

        fun safeError(error: Exception): UiText =
            when (error) {
                is javax.net.ssl.SSLException -> UiText.Res(R.string.studio_error_certificate)
                is StudioHttpException ->
                    if (error.status == 401 || error.status == 403) UiText.Res(R.string.studio_error_access_denied) else error.uiText
                is UserFacing -> error.uiText
                is InvalidPackageException ->
                    UiText.res(R.string.studio_error_invalid_package, error.uiText ?: UiText.Plain(error.message.orEmpty().take(500)))
                is IllegalArgumentException, is IllegalStateException ->
                    error.message?.let { UiText.Plain(it.take(500)) } ?: UiText.Res(R.string.studio_error_invalid_input)
                is IOException -> UiText.Res(R.string.studio_error_io)
                else -> UiText.Res(R.string.studio_error_generic)
            }
    }
}

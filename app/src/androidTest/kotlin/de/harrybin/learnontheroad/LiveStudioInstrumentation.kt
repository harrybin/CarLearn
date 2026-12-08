package de.harrybin.learnontheroad

import android.app.Instrumentation
import android.content.ComponentName
import android.os.Bundle
import android.os.Looper
import android.util.AtomicFile
import androidx.media3.common.MediaItem
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import de.harrybin.learnontheroad.core.playback.ArtworkProvider
import de.harrybin.learnontheroad.core.playback.CueEngine
import de.harrybin.learnontheroad.core.playback.LearnOnTheRoadGraph
import de.harrybin.learnontheroad.core.playback.LearnOnTheRoadPlaybackService
import de.harrybin.learnontheroad.core.studio.PairingPayload
import de.harrybin.learnontheroad.core.studio.PairingStore
import de.harrybin.learnontheroad.core.studio.PinnedStudioClient
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import java.io.File
import java.util.UUID
import java.util.concurrent.TimeUnit

/** Explicit ADB-only integration harness; it never drives or captures application UI. */
class LiveStudioInstrumentation : Instrumentation() {
    private lateinit var options: Bundle

    override fun onCreate(arguments: Bundle?) {
        super.onCreate(arguments)
        options = arguments ?: Bundle()
        start()
    }

    override fun onStart() {
        val result = Bundle()
        val pairingFile = File(targetContext.filesDir, "live-pairing.txt")
        val download = File(targetContext.cacheDir, "live-studio.clpkg")
        AtomicFile(File(targetContext.filesDir, "live-result.json")).delete()
        var resultCode = 0
        try {
            val resumeJob = options.getString("jobId")
            require(resumeJob != null || pairingFile.isFile) { "Provide private files/live-pairing.txt before this explicit live test" }
            runBlocking {
                val paired =
                    if (resumeJob == null) {
                        val scanned = PairingPayload.parse(pairingFile.readText().trim())
                        PinnedStudioClient(scanned)
                            .pair()
                            .also { PairingStore(targetContext).save(it) }
                    } else {
                        PairingStore(targetContext).load() ?: error("Previously verified pairing is missing")
                    }
                val restored = PairingStore(targetContext).load() ?: error("Keystore pairing was not persisted")
                check(restored.publicKey.contentEquals(paired.publicKey))
                check(restored.pairing.token == paired.pairing.token)
                var rejected = false
                try {
                    PinnedStudioClient(restored.pairing.copy(certSha256 = "0".repeat(64))).models()
                } catch (expected: javax.net.ssl.SSLException) {
                    rejected = true
                }
                check(rejected) { "An incorrect certificate fingerprint was accepted" }
                val client = PinnedStudioClient(restored.pairing)
                check(client.models().isNotEmpty())
                val url = options.getString("url") ?: error("Certification URL argument is required")
                val language = options.getString("language") ?: error("Language argument is required")
                val preview = client.preview(url, language)
                check(preview.chapterCount > 0)
                val submission = UUID.randomUUID().toString()
                val jobId = resumeJob ?: client.submit(url, language, "auto", submission)
                if (resumeJob == null) check(client.submit(url, language, "auto", submission) == jobId)
                result.putString("jobId", jobId)
                val deadline = System.nanoTime() + TimeUnit.HOURS.toNanos(4)
                while (true) {
                    val job = client.job(jobId)
                    check(job.status != "failed") { job.message }
                    check(System.nanoTime() < deadline) { "Studio build exceeded four hours" }
                    if (job.status == "completed") {
                        check(job.packageReady)
                        break
                    }
                    sendStatus(0, Bundle().apply { putString("progress", "${job.progress} ${job.message}") })
                    delay(10_000)
                }
                client.download(jobId, download)
                val graph = LearnOnTheRoadGraph.get(targetContext)
                val course = download.inputStream().use { graph.repository.import(it, paired.publicKey) }
                check(course.manifest.chapters.size == preview.chapterCount)
                check(course.manifest.language.substringBefore('-') == language)
                result.putInt("chapters", course.manifest.chapters.size)
                result.putString("course", course.id)
                val token = SessionToken(targetContext, ComponentName(targetContext, LearnOnTheRoadPlaybackService::class.java))
                val controller =
                    MediaController
                        .Builder(targetContext, token)
                        .setApplicationLooper(Looper.getMainLooper())
                        .buildAsync()
                        .get(30, TimeUnit.SECONDS)
                try {
                    val chapter =
                        course.manifest.chapters.first {
                            val engine = CueEngine(course.cues.forChapter(it.id))
                            engine.markers
                                .mapNotNull { start -> engine.activeAt(start + 100)?.visualId }
                                .distinct()
                                .size >= 2
                        }
                    val cues = course.cues.chapters.getValue(chapter.id)
                    val engine = CueEngine(cues)
                    val positions =
                        engine.markers
                            .mapNotNull { start ->
                                engine.activeAt(start + 100)?.let { (start + 100) to it.visualId }
                            }.distinctBy { it.second }
                    runOnMainSync {
                        controller.setMediaItem(MediaItem.Builder().setMediaId("chapter/${course.id}/${chapter.id}").build())
                        controller.prepare()
                        controller.play()
                    }
                    delay(3_000)
                    val artworks = mutableSetOf<String>()
                    for ((position, _) in positions.take(2)) {
                        runOnMainSync { controller.seekTo(position) }
                        delay(1_500)
                        runOnMainSync {
                            check(controller.isPlaying) { "Playback did not start" }
                            val uri = controller.mediaMetadata.artworkUri ?: error("Media-session artwork missing")
                            val cue = engine.activeAt(controller.currentPosition) ?: error("No cue at the live playback position")
                            val visual = course.manifest.visuals.single { it.id == cue.visualId }
                            val expected = ArtworkProvider.uri("${targetContext.packageName}.artwork", course.id, visual.drivingImage)
                            check(uri == expected) { "Cue and media-session artwork disagree: $uri" }
                            artworks += uri.toString()
                        }
                    }
                    check(artworks.size == 2) { "Artwork did not change across two cues" }
                    result.putString("artworkSync", "Two real cues matched changing media-session artwork during playback")
                } finally {
                    runOnMainSync {
                        controller.pause()
                        controller.release()
                    }
                }
            }
            result.putString("result", "HTTPS pin, Keystore, idempotent job, download, signed import and playback artwork verified")
        } catch (error: Exception) {
            result.putString("error", "${error.javaClass.simpleName}: ${error.message}")
            resultCode = 1
        } finally {
            for (file in listOf(pairingFile, download)) {
                if (file.exists() && !file.delete()) {
                    resultCode = 1
                    result.putString("error", "Could not remove private live-test scratch: ${file.name}")
                }
            }
        }
        finishRecorded(resultCode, result)
    }

    private fun finishRecorded(
        code: Int,
        result: Bundle,
    ) {
        val report = JSONObject().put("code", code).put("chapters", result.getInt("chapters"))
        for (key in listOf("jobId", "course", "artworkSync", "result", "error")) {
            result.getString(key)?.let { report.put(key, it) }
        }
        val output = AtomicFile(File(targetContext.filesDir, "live-result.json"))
        val stream = output.startWrite()
        try {
            stream.write(report.toString().toByteArray(Charsets.UTF_8))
            output.finishWrite(stream)
        } catch (error: java.io.IOException) {
            output.failWrite(stream)
            throw error
        }
        finish(code, result)
    }
}

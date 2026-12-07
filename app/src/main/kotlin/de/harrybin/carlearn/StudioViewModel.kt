package de.harrybin.carlearn

import android.app.Application
import android.content.Intent
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.workDataOf
import de.harrybin.carlearn.core.model.AuthoringNotes
import de.harrybin.carlearn.core.studio.PairingPayload
import de.harrybin.carlearn.core.studio.PairingScan
import de.harrybin.carlearn.core.studio.PairingStore
import de.harrybin.carlearn.core.studio.PinnedStudioClient
import de.harrybin.carlearn.core.studio.StudioModel
import de.harrybin.carlearn.core.studio.StudioPreview
import de.harrybin.carlearn.core.studio.StudioRequest
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.util.UUID
import java.util.concurrent.TimeUnit

data class StudioUiState(
    val pairedHost: String? = null,
    val pairingCode: String = "",
    val url: String = "",
    val models: List<StudioModel> = emptyList(),
    val model: String? = null,
    val language: String? = null,
    val instructions: String = "",
    val busy: Boolean = false,
    val error: String? = null,
    val routeRequest: Int = 0,
    val preview: StudioPreview? = null,
    val busyMessage: String = "",
    val pendingPairing: PairingPayload? = null,
    val pairingError: String? = null,
    val outboxStatus: String? = null,
)

data class StudioWork(
    val info: WorkInfo,
    val request: StudioRequest?,
)

class StudioViewModel(
    application: Application,
) : AndroidViewModel(application) {
    private val store = PairingStore(application)
    private val mutableState = MutableStateFlow(StudioUiState())
    val state = mutableState.asStateFlow()
    val workManager = WorkManager.getInstance(application)
    val jobs =
        workManager.getWorkInfosByTagFlow(TAG).map { work ->
            withContext(Dispatchers.IO) {
                work.map {
                    val request =
                        try {
                            store.request(it.id.toString())
                        } catch (error: IllegalArgumentException) {
                            mutableState.update { state ->
                                state.copy(
                                    error = "Gespeicherte Auftragsdaten sind ungültig. Bitte den Auftrag erneut eingeben.",
                                )
                            }
                            null
                        } catch (error: IOException) {
                            mutableState.update { state ->
                                state.copy(
                                    error = "Gespeicherte Auftragsdaten können nicht gelesen werden. Bitte Speicher prüfen.",
                                )
                            }
                            null
                        }
                    StudioWork(it, request)
                }
            }
        }

    private val pairingLoaded = CompletableDeferred<Unit>()

    init {
        action {
            try {
                val paired = withContext(Dispatchers.IO) { store.load() }
                mutableState.value = mutableState.value.copy(pairedHost = paired?.pairing?.host)
            } finally {
                pairingLoaded.complete(Unit)
            }
        }
    }

    fun editPairing(value: String) {
        mutableState.value = mutableState.value.copy(pairingCode = value, error = null, pairingError = null)
    }

    fun editUrl(value: String) {
        mutableState.value =
            mutableState.value.copy(url = value, language = PinnedStudioClient.sourceLanguage(value), preview = null, error = null)
    }

    fun selectModel(value: String?) {
        mutableState.value = mutableState.value.copy(model = value)
    }

    fun editInstructions(value: String) {
        mutableState.value = mutableState.value.copy(instructions = value.take(AuthoringNotes.MAX_LENGTH), error = null)
    }

    fun selectLanguage(value: String) {
        mutableState.value = mutableState.value.copy(language = value, preview = null, error = null)
    }

    fun receive(intent: Intent) {
        if (intent.action !in setOf(Intent.ACTION_SEND, Intent.ACTION_VIEW) && !intent.getBooleanExtra("studio", false)) return
        mutableState.value = mutableState.value.copy(routeRequest = mutableState.value.routeRequest + 1)
        when (intent.action) {
            Intent.ACTION_SEND -> editUrl(intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty().take(4096))
            Intent.ACTION_VIEW -> {
                val uri = intent.data ?: return
                if (uri.scheme == "carlearn") {
                    openPairingLink(uri.toString())
                } else if (uri.scheme == "content") {
                    viewModelScope.launch {
                        state.first { !it.busy }
                        importFile(uri)
                    }
                }
            }
        }
    }

    /** QR code read by the in-app scanner: a valid Studio code pairs immediately. */
    fun scanned(raw: String?) {
        PairingScan
            .interpret(raw)
            .onSuccess { pairWith(it) }
            .onFailure { mutableState.update { state -> state.copy(pairingError = it.message) } }
    }

    fun scanFailed(cancelledByUser: Boolean = false) {
        mutableState.update { it.copy(pairingError = PairingScan.scanFailure(cancelledByUser)) }
    }

    /** Deep link from another scanner app: pair right away, but confirm before replacing an existing pairing. */
    fun openPairingLink(raw: String) {
        PairingScan
            .interpret(raw)
            .onSuccess { payload ->
                viewModelScope.launch {
                    // A cold start delivers the link before the stored pairing is known.
                    pairingLoaded.await()
                    state.first { !it.busy }
                    if (mutableState.value.pairedHost == null) {
                        pairWith(payload)
                    } else {
                        mutableState.update { it.copy(pendingPairing = payload, pairingError = null) }
                    }
                }
            }.onFailure { mutableState.update { state -> state.copy(pairingError = it.message) } }
    }

    fun confirmPairing() {
        val payload = mutableState.value.pendingPairing ?: return
        mutableState.update { it.copy(pendingPairing = null) }
        pairWith(payload)
    }

    fun dismissPairing() {
        mutableState.update { it.copy(pendingPairing = null) }
    }

    fun pair() {
        val payload =
            try {
                PairingPayload.parse(mutableState.value.pairingCode)
            } catch (error: IllegalArgumentException) {
                mutableState.update { it.copy(pairingError = error.message) }
                return
            }
        pairWith(payload)
    }

    private fun pairWith(payload: PairingPayload) =
        action("Studio wird gekoppelt …", { state, error ->
            state.copy(
                pairingError =
                    PairingScan.pairingError(error) ?: StudioWorker.safeError(error),
            )
        }) {
            val client = PinnedStudioClient(payload)
            val trusted = client.pair()
            withContext(Dispatchers.IO) { store.save(trusted) }
            mutableState.value =
                mutableState.value.copy(pairedHost = payload.host, pairingCode = "", models = emptyList(), model = null, preview = null)
            mutableState.value = mutableState.value.copy(models = PinnedStudioClient(trusted.pairing).models())
        }

    fun reloadModels() =
        action {
            val trusted = withContext(Dispatchers.IO) { store.load() } ?: error("Bitte zuerst koppeln")
            mutableState.value = mutableState.value.copy(models = PinnedStudioClient(trusted.pairing).models())
        }

    fun submit() =
        action {
            val url = mutableState.value.url.trim()
            PinnedStudioClient.validateSourceUrl(url)
            require(mutableState.value.language in setOf("de", "en")) { "Bitte eine Hörbuchsprache wählen" }
            val preview = mutableState.value.preview ?: error("Bitte zuerst die Kursvorschau laden")
            require(preview.sourceUrl == url && preview.language == mutableState.value.language) { "Bitte die aktuelle Kursvorschau laden" }
            enqueue(url = url, instructions = AuthoringNotes.normalize(mutableState.value.instructions))
        }

    fun preview() =
        action("Kursvorschau wird geladen. Große Kurse können mehrere Minuten dauern.") {
            val url = mutableState.value.url.trim()
            val language = mutableState.value.language ?: error("Bitte eine Hörbuchsprache wählen")
            val trusted = withContext(Dispatchers.IO) { store.load() } ?: error("Bitte zuerst koppeln")
            val preview = PinnedStudioClient(trusted.pairing).preview(url, language)
            if (mutableState.value.url.trim() == url && mutableState.value.language == language) {
                mutableState.value = mutableState.value.copy(preview = preview)
            }
        }

    fun importFile(uri: Uri) =
        action {
            val trusted = withContext(Dispatchers.IO) { store.load() } ?: error("Für signierte Dateien bitte zuerst mit dem Studio koppeln")
            val file = File(getApplication<Application>().filesDir, "incoming-${UUID.randomUUID()}.clpkg")
            try {
                withContext(Dispatchers.IO) {
                    getApplication<Application>().contentResolver.openInputStream(uri)?.use { input ->
                        file.outputStream().use { output ->
                            val buffer = ByteArray(64 * 1024)
                            var total = 0L
                            while (true) {
                                val count = input.read(buffer)
                                if (count < 0) break
                                total += count
                                require(total <= 1024L * 1024 * 1024) { "Lernpaket zu groß" }
                                output.write(buffer, 0, count)
                            }
                        }
                    } ?: error("Datei nicht lesbar")
                }
                enqueue(file = file.name, fingerprint = trusted.pairing.certSha256)
            } catch (error: Exception) {
                file.delete()
                throw error
            }
        }

    private suspend fun enqueue(
        url: String? = null,
        file: String? = null,
        fingerprint: String? = null,
        model: String? = mutableState.value.model,
        language: String? = mutableState.value.language,
        jobId: String? = null,
        submissionId: String? = null,
        instructions: String? = null,
    ) {
        val trusted = withContext(Dispatchers.IO) { store.load() } ?: error("Bitte zuerst koppeln")
        val networkType = if (file == null) NetworkType.CONNECTED else NetworkType.NOT_REQUIRED
        val metadata =
            StudioRequest(
                url,
                file,
                model,
                language,
                fingerprint ?: trusted.pairing.certSha256,
                java.util.Base64
                    .getEncoder()
                    .encodeToString(trusted.publicKey),
                submissionId ?: UUID.randomUUID().toString(),
                System.currentTimeMillis(),
                jobId,
                instructions,
            )
        val request =
            OneTimeWorkRequestBuilder<StudioWorker>()
                .addTag(TAG)
                .setInputData(
                    workDataOf(
                        "url" to url,
                        "file" to file,
                        "model" to model,
                        "language" to language,
                        "fingerprint" to metadata.fingerprint,
                        "publicKey" to metadata.publicKey,
                        "jobId" to jobId,
                        "submissionId" to metadata.submissionId,
                        "instructions" to instructions,
                    ),
                ).setConstraints(
                    Constraints
                        .Builder()
                        .setRequiredNetworkType(networkType)
                        .build(),
                ).setBackoffCriteria(BackoffPolicy.LINEAR, 10, TimeUnit.SECONDS)
                .build()
        withContext(Dispatchers.IO) {
            store.saveRequest(request.id.toString(), metadata)
            workManager.enqueueUniqueWork("studio-${request.id}", ExistingWorkPolicy.KEEP, request).result.get()
        }
    }

    private val failedOutbox = mutableSetOf<String>()
    private val attemptedOutbox = mutableSetOf<String>()

    /** One poll of the paired PC's outbox; new courses are transferred by [StudioWorker] so leaving the app does not abort them. */
    suspend fun pollOutbox() {
        val trusted = withContext(Dispatchers.IO) { store.load() }
        if (trusted == null) {
            mutableState.update { it.copy(outboxStatus = null) }
            return
        }
        val status =
            try {
                val packages = PinnedStudioClient(trusted.pairing).outbox()
                val publicKey =
                    java.util.Base64
                        .getEncoder()
                        .encodeToString(trusted.publicKey)
                // A failed transfer is retried only after the PC withdrew and re-sent the course, or after an app restart.
                failedOutbox.retainAll(packages.map { it.sha256 }.toSet())
                withContext(Dispatchers.IO) {
                    for (entry in packages) {
                        val name = "outbox-${entry.sha256}"
                        if (entry.sha256 in failedOutbox) continue
                        if (workManager
                                .getWorkInfosForUniqueWork(name)
                                .get()
                                .lastOrNull()
                                ?.state == WorkInfo.State.FAILED &&
                            name in attemptedOutbox
                        ) {
                            failedOutbox += entry.sha256
                            continue
                        }
                        attemptedOutbox += name
                        val request =
                            OneTimeWorkRequestBuilder<StudioWorker>()
                                .addTag(TAG)
                                .addTag(OUTBOX_TAG)
                                .setInputData(
                                    workDataOf(
                                        "outboxId" to entry.id,
                                        "title" to entry.displayTitle,
                                        "sha256" to entry.sha256,
                                        "sizeBytes" to entry.sizeBytes,
                                        "fingerprint" to trusted.pairing.certSha256,
                                        "publicKey" to publicKey,
                                    ),
                                ).setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                                .setBackoffCriteria(BackoffPolicy.LINEAR, 10, TimeUnit.SECONDS)
                                .build()
                        // KEEP: a running transfer is not restarted; a finished one is repeated only if the PC still offers it.
                        workManager.enqueueUniqueWork(name, ExistingWorkPolicy.KEEP, request).result.get()
                    }
                }
                val pending = packages.count { it.sha256 !in failedOutbox }
                if (pending == 0) null else "$pending Kurs(e) vom PC werden übertragen"
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: de.harrybin.carlearn.core.studio.StudioHttpException) {
                when (error.status) {
                    401, 403 -> "PC-Zugang abgelehnt. Bitte im Studio den QR-Code neu scannen."
                    404 -> null // Studio CLI without outbox
                    else -> "PC-Freigabe meldet HTTP ${error.status}"
                }
            } catch (error: IOException) {
                "PC nicht erreichbar: PC-Freigabe aus oder anderes WLAN"
            } catch (error: IllegalArgumentException) {
                "Ungültige Antwort der PC-Freigabe: ${error.message}"
            }
        mutableState.update { it.copy(outboxStatus = status) }
    }

    fun cancel(id: UUID) {
        action {
            withContext(Dispatchers.IO) {
                val request = store.request(id.toString())
                workManager.cancelWorkById(id).result.get()
                request?.file?.takeIf { Regex("incoming-[A-Za-z0-9-]+\\.clpkg").matches(it) }?.let {
                    File(getApplication<Application>().filesDir, it).delete()
                }
            }
        }
    }

    fun retry(work: StudioWork) =
        action {
            val request = work.request ?: error("Auftragsdaten fehlen; bitte URL oder Datei erneut eingeben")
            val url = request.url ?: error("Bitte die signierte Datei erneut öffnen")
            val trusted = withContext(Dispatchers.IO) { store.load() } ?: error("Bitte zuerst koppeln")
            val sameStudio =
                !work.info.outputData.getBoolean("newJob", false) &&
                    trusted.pairing.certSha256 == request.fingerprint &&
                    java.util.Base64
                        .getEncoder()
                        .encodeToString(trusted.publicKey) == request.publicKey
            val jobId = if (sameStudio) withContext(Dispatchers.IO) { store.jobId(work.info.id.toString()) ?: request.jobId } else null
            enqueue(
                url = url,
                model = request.model,
                language = request.language,
                jobId = jobId,
                submissionId = if (sameStudio) request.submissionId else null,
                instructions = request.instructions,
            )
        }

    private fun action(
        message: String = "Vorgang läuft",
        report: (StudioUiState, Exception) -> StudioUiState = { state, error -> state.copy(error = StudioWorker.safeError(error)) },
        block: suspend () -> Unit,
    ) {
        if (mutableState.value.busy) return
        mutableState.value = mutableState.value.copy(busy = true, error = null, pairingError = null, busyMessage = message)
        viewModelScope.launch {
            try {
                block()
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                mutableState.value = report(mutableState.value, error)
            } finally {
                mutableState.value = mutableState.value.copy(busy = false)
            }
        }
    }

    companion object {
        const val TAG = "studio-job"
        const val OUTBOX_TAG = "studio-outbox"
    }
}

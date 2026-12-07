package de.harrybin.carlearn.core.hermes

import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class HermesUiState(
    val baseUrl: String? = null,
    val username: String? = null,
    val fingerprint: String? = null,
    val packages: List<HermesPackageItem> = emptyList(),
    val activeJob: RemoteJob? = null,
    val busy: Boolean = false,
    val message: String? = null,
    val keyChange: KeyChangedException? = null,
) {
    val connected: Boolean get() = baseUrl != null && fingerprint != null
}

/** UI-facing state holder for the "Hermes" import source. Pure Kotlin so it stays JVM-testable. */
class HermesController(
    private val repository: HermesRepository,
    private val scope: CoroutineScope,
    private val io: CoroutineDispatcher = Dispatchers.IO,
    private val pollIntervalMs: Long = 3_000,
) {
    private val _state = MutableStateFlow(initialState())
    val state: StateFlow<HermesUiState> = _state.asStateFlow()
    private var polling: Job? = null

    /** Credentials of the last connect attempt, kept in memory only so a key change can be confirmed. */
    private var lastAttempt: HermesAccount? = null

    fun connect(
        baseUrl: String,
        username: String,
        password: String,
        trustNewKey: Boolean = false,
    ) = launchTask("Verbinde mit Hermes …") {
        val account = HermesAccount(baseUrl, username, password)
        lastAttempt = account
        val connection = repository.connect(account, trustNewKey)
        lastAttempt = null
        _state.update { initialState().copy(fingerprint = connection.fingerprint) }
        loadPackages()
    }

    /** Re-connects with the last attempted credentials, accepting the new signing key the user just confirmed. */
    fun confirmNewKey() {
        val account = lastAttempt ?: return dismissMessage()
        connect(account.baseUrl, account.username, account.password, trustNewKey = true)
    }

    fun refresh() = launchTask(null) { loadPackages() }

    fun install(item: HermesPackageItem) =
        launchTask("Lade „${item.remote.title}“ …") {
            val course = repository.install(item.remote)
            loadPackages()
            _state.update { it.copy(message = "„${course.manifest.title}“ ist jetzt in CarLearn verfügbar.") }
        }

    /** Starts a build on Hermes. [language] must be set when [HermesLanguages.detect] cannot derive it. */
    fun createPackage(
        url: String,
        language: String?,
        instructions: String? = null,
    ) = launchTask("Auftrag wird an Hermes gesendet …") {
        val job = repository.createJob(url.trim(), language, instructions)
        _state.update { it.copy(activeJob = job) }
        poll(job.id)
    }

    fun cancelJob() {
        val job = _state.value.activeJob ?: return
        launchTask(null) { _state.update { it.copy(activeJob = repository.cancelJob(job.id)) } }
    }

    fun disconnect() {
        polling?.cancel()
        repository.disconnect()
        _state.value = HermesUiState()
    }

    fun dismissMessage() = _state.update { it.copy(message = null, keyChange = null) }

    private fun poll(jobId: String) {
        polling?.cancel()
        polling =
            scope.launch {
                while (true) {
                    delay(pollIntervalMs)
                    val job =
                        runCatching { withContext(io) { repository.job(jobId) } }
                            .getOrElse { error ->
                                _state.update { it.copy(message = describe(error)) }
                                continue
                            }
                    _state.update { it.copy(activeJob = job) }
                    if (job.isFinished) {
                        onFinished(job)
                        break
                    }
                }
            }
    }

    private suspend fun onFinished(job: RemoteJob) {
        if (job.state != "succeeded") {
            val text = if (job.state == "cancelled") "Auftrag abgebrochen." else "Erstellung fehlgeschlagen: ${job.error ?: job.message}"
            _state.update { it.copy(message = text) }
            return
        }
        withContext(io) { loadPackages() }
        val item = _state.value.packages.firstOrNull { it.remote.id == job.packageId }
        if (item != null && !item.installed) install(item)
    }

    private fun launchTask(
        progress: String?,
        block: suspend () -> Unit,
    ) {
        scope.launch {
            _state.update { it.copy(busy = true, message = progress ?: it.message, keyChange = null) }
            try {
                withContext(io) { block() }
                _state.update { it.copy(message = if (it.message == progress) null else it.message) }
            } catch (e: KeyChangedException) {
                _state.update { it.copy(keyChange = e, message = e.message) }
            } catch (e: Exception) {
                _state.update { it.copy(message = describe(e)) }
            } finally {
                _state.update { it.copy(busy = false) }
            }
        }
    }

    private fun loadPackages() {
        val packages = repository.packages()
        _state.update { it.copy(packages = packages) }
    }

    private fun initialState(): HermesUiState {
        val account = repository.account
        return HermesUiState(baseUrl = account?.baseUrl, username = account?.username, fingerprint = repository.pinnedKey?.fingerprint)
    }

    private fun describe(error: Throwable): String = error.message ?: error.javaClass.simpleName
}

package de.harrybin.learnontheroad

import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalResources
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.google.mlkit.common.MlKitException
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import de.harrybin.learnontheroad.core.designsystem.LearnOnTheRoadTheme
import de.harrybin.learnontheroad.core.designsystem.asString
import de.harrybin.learnontheroad.core.designsystem.resolve
import de.harrybin.learnontheroad.core.designsystem.toUiText
import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.playback.LearnOnTheRoadGraph
import de.harrybin.learnontheroad.feature.library.HermesScreen
import de.harrybin.learnontheroad.feature.library.LibraryScreen
import de.harrybin.learnontheroad.feature.player.BookmarksScreen
import de.harrybin.learnontheroad.feature.player.PlayerScreen
import de.harrybin.learnontheroad.feature.player.PlayerViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private const val OUTBOX_POLL_MS = 5_000L

class MainActivity : ComponentActivity() {
    private val studio: StudioViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) studio.receive(intent)
        setContent { LearnOnTheRoadTheme { LearnOnTheRoadRoot(studio) } }
        // Courses released on the PC ("An Handy senden") arrive while the app is visible; transfers then run in WorkManager.
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    studio.pollOutbox()
                    delay(OUTBOX_POLL_MS)
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        studio.receive(intent)
    }
}

@Composable
private fun LearnOnTheRoadRoot(studio: StudioViewModel) {
    val context = LocalContext.current
    val graph by produceState<LearnOnTheRoadGraph?>(null) {
        value = withContext(Dispatchers.IO) { LearnOnTheRoadGraph.get(context) }
    }
    val g = graph ?: return
    val courses by g.repository.courses.collectAsStateWithLifecycle()
    val listening by g.listening.state.collectAsStateWithLifecycle()
    val player: PlayerViewModel = viewModel()
    val playerState by player.state.collectAsStateWithLifecycle()
    var showPlayer by rememberSaveable { mutableStateOf(false) }
    var showBookmarks by rememberSaveable { mutableStateOf(false) }
    var bookmarkMessage by remember { mutableStateOf<String?>(null) }
    var showStudio by rememberSaveable { mutableStateOf(false) }
    val studioState by studio.state.collectAsStateWithLifecycle()
    val jobs by studio.jobs.collectAsStateWithLifecycle(initialValue = emptyList())
    LaunchedEffect(studioState.pairingCode, studioState.url, studioState.error, studioState.pairingError) {
        if (studioState.pairingCode.isNotBlank() ||
            studioState.url.isNotBlank() ||
            studioState.error != null ||
            studioState.pairingError != null
        ) {
            showStudio = true
        }
    }
    LaunchedEffect(studioState.routeRequest) {
        if (studioState.routeRequest > 0) showStudio = true
    }
    val startScan: () -> Unit = {
        GmsBarcodeScanning
            .getClient(context, GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build())
            .startScan()
            .addOnSuccessListener { studio.scanned(it.rawValue) }
            .addOnCanceledListener { studio.scanFailed(cancelledByUser = true) }
            .addOnFailureListener {
                studio.scanFailed(cancelledByUser = (it as? MlKitException)?.errorCode == MlKitException.CODE_SCANNER_CANCELLED)
            }
    }
    var showHermes by rememberSaveable { mutableStateOf(false) }
    var hermesUrl by rememberSaveable { mutableStateOf("") }
    val hermes = remember(g) { (context.applicationContext as LearnOnTheRoadApplication).hermes(g) }
    val hermesState by hermes.state.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    val resources = LocalResources.current
    var libraryMessage by rememberSaveable { mutableStateOf<String?>(null) }
    val notificationPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }

    val importer =
        rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            if (uri == null) return@rememberLauncherForActivityResult
            studio.importFile(uri)
        }

    if (showHermes) {
        BackHandler { showHermes = false }
        HermesScreen(state = hermesState, actions = hermes, onBack = { showHermes = false }, initialUrl = hermesUrl)
    } else if (showStudio) {
        BackHandler { showStudio = false }
        StudioScreen(
            state = studioState,
            jobs = jobs,
            onPairing = studio::editPairing,
            onUrl = studio::editUrl,
            onPair = studio::pair,
            onScan = startScan,
            onConfirmPairing = studio::confirmPairing,
            onDismissPairing = studio::dismissPairing,
            onPreview = studio::preview,
            onSubmit = {
                if (Build.VERSION.SDK_INT >= 33) notificationPermission.launch(android.Manifest.permission.POST_NOTIFICATIONS)
                studio.submit()
            },
            onModels = studio::reloadModels,
            onModel = studio::selectModel,
            onLanguage = studio::selectLanguage,
            onInstructions = studio::editInstructions,
            onFile = { importer.launch(arrayOf("application/zip", "application/octet-stream", "application/vnd.carlearn.package")) },
            onCancel = studio::cancel,
            onRetry = studio::retry,
            onBack = { showStudio = false },
            onDelegateHermes = {
                hermesUrl = studioState.url.trim()
                showStudio = false
                showHermes = true
                if (hermesState.connected) hermes.refresh()
            },
        )
    } else if (showBookmarks) {
        BackHandler { showBookmarks = false }
        BookmarksScreen(
            bookmarks = listening.bookmarks,
            courses = courses,
            onPlay = {
                player.playBookmark(it)
                showBookmarks = false
                showPlayer = true
            },
            onDelete = {
                scope.launch {
                    bookmarkMessage =
                        runCatching { withContext(Dispatchers.IO) { g.listening.removeBookmark(it) } }
                            .fold({ null }, { resources.getString(R.string.bookmarks_delete_failed) })
                }
            },
            onBack = { showBookmarks = false },
            message = bookmarkMessage,
        )
    } else if (showPlayer) {
        BackHandler { showPlayer = false }
        PlayerScreen(
            state = playerState,
            actions = player,
            resolveImage = player::resolveImage,
            onBack = { showPlayer = false },
            onBookmarks = { showBookmarks = true },
        )
    } else {
        LibraryScreen(
            courses = courses,
            listening = listening,
            resolveImage = { courseId, path -> path?.let { g.repository.resolve(courseId, it) } },
            onPlay = { courseId, chapterId ->
                player.play(courseId, chapterId)
                showPlayer = true
            },
            onImport = { showStudio = true },
            onBookmarks = { showBookmarks = true },
            onScan = {
                showStudio = true
                startScan()
            },
            onDelete = { courseId ->
                scope.launch {
                    val title =
                        g.repository
                            .course(courseId)
                            ?.manifest
                            ?.title ?: courseId
                    libraryMessage =
                        runCatching { withContext(Dispatchers.IO) { g.deleteCourse(courseId) } }
                            .fold({ null }, { error ->
                                resources.getString(
                                    R.string.library_delete_failed,
                                    title,
                                    error.toUiText(UiText.Res(R.string.studio_error_generic)).resolve(resources),
                                )
                            })
                }
            },
            message =
                libraryMessage ?: studioState.outboxStatus
                    ?.takeIf { it.showInLibrary }
                    ?.text
                    ?.asString(),
            onHermes = {
                hermesUrl = ""
                showHermes = true
                if (hermesState.connected) hermes.refresh()
            },
            onOpenFile = { importer.launch(arrayOf("application/zip", "application/octet-stream", "application/vnd.carlearn.package")) },
            pcStatus =
                studioState.pairedHost?.let { host ->
                    studioState.outboxStatus?.let { stringResource(R.string.pc_status_paired_with_status, host, it.text.asString()) }
                        ?: stringResource(R.string.pc_status_paired_with, host)
                }
                    ?: stringResource(R.string.pc_status_not_paired),
            hermesStatus =
                if (hermesState.connected) {
                    stringResource(
                        R.string.hermes_status_connected,
                        hermesState.baseUrl
                            ?.removePrefix("https://")
                            ?.removeSuffix("/")
                            .orEmpty(),
                    )
                } else {
                    stringResource(R.string.hermes_status_not_connected)
                },
        )
    }
}

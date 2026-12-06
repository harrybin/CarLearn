package de.harrybin.carlearn

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import de.harrybin.carlearn.core.designsystem.CarLearnTheme
import de.harrybin.carlearn.core.playback.CarLearnGraph
import de.harrybin.carlearn.feature.library.HermesScreen
import de.harrybin.carlearn.feature.library.LibraryScreen
import de.harrybin.carlearn.feature.player.PlayerScreen
import de.harrybin.carlearn.feature.player.PlayerViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContent { CarLearnTheme { CarLearnRoot() } }
    }
}

@Composable
private fun CarLearnRoot() {
    val context = LocalContext.current
    val graph by produceState<CarLearnGraph?>(null) {
        value = withContext(Dispatchers.IO) { CarLearnGraph.get(context) }
    }
    val g = graph ?: return
    val courses by g.repository.courses.collectAsStateWithLifecycle()
    val listening by g.listening.state.collectAsStateWithLifecycle()
    val player: PlayerViewModel = viewModel()
    val playerState by player.state.collectAsStateWithLifecycle()
    var showPlayer by rememberSaveable { mutableStateOf(false) }
    var showHermes by rememberSaveable { mutableStateOf(false) }
    val hermes = remember(g) { (context.applicationContext as CarLearnApplication).hermes(g) }
    val hermesState by hermes.state.collectAsStateWithLifecycle()
    var message by rememberSaveable { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    val importer =
        rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            if (uri == null) return@rememberLauncherForActivityResult
            scope.launch {
                message =
                    withContext(Dispatchers.IO) {
                        runCatching {
                            context.contentResolver.openInputStream(uri)?.use(g.repository::import)
                                ?: error("Datei nicht lesbar")
                        }.fold({ null }, { "Import fehlgeschlagen: ${it.message}" })
                    }
            }
        }

    if (showHermes) {
        BackHandler { showHermes = false }
        HermesScreen(state = hermesState, actions = hermes, onBack = { showHermes = false })
    } else if (showPlayer) {
        BackHandler { showPlayer = false }
        PlayerScreen(
            state = playerState,
            actions = player,
            resolveImage = player::resolveImage,
            onBack = { showPlayer = false },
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
            onImport = { importer.launch(arrayOf("application/zip", "application/octet-stream", "*/*")) },
            message = message,
            onHermes = {
                showHermes = true
                if (hermesState.connected) hermes.refresh()
            },
        )
    }
}

package de.harrybin.carlearn.feature.player

import androidx.compose.animation.Crossfade
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Bedtime
import androidx.compose.material.icons.filled.BookmarkAdd
import androidx.compose.material.icons.filled.FastForward
import androidx.compose.material.icons.filled.FastRewind
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Replay
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material.icons.filled.Speed
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import de.harrybin.carlearn.core.designsystem.FileImage
import de.harrybin.carlearn.core.model.Visual
import java.io.File
import java.util.Locale

/** Callbacks of the player screen, kept separate so the screen stays previewable/testable. */
interface PlayerActions {
    fun togglePlay()

    fun seekBy(deltaMs: Long)

    fun seekTo(positionMs: Long)

    fun next()

    fun previous()

    fun cycleSpeed()

    fun cycleSleepTimer()

    fun bookmark()

    fun repeatPassage()
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlayerScreen(
    state: PlayerUiState,
    actions: PlayerActions,
    resolveImage: (String?) -> File?,
    onBack: () -> Unit,
) {
    var fullscreen by remember { mutableStateOf<Visual?>(null) }
    val snapshot = state.snapshot
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(snapshot?.courseTitle ?: "Player", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = {
                    IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Zurück") }
                },
            )
        },
    ) { padding ->
        Column(
            Modifier
                .padding(padding)
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp),
        ) {
            VisualPane(snapshot?.visual, resolveImage, onOpen = { fullscreen = it })
            Spacer(Modifier.height(16.dp))
            if (snapshot != null) {
                Text(
                    "Kapitel ${snapshot.chapterIndex + 1} von ${snapshot.chapterCount}",
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary,
                )
                Text(snapshot.chapterTitle, style = MaterialTheme.typography.headlineSmall)
                Spacer(Modifier.height(8.dp))
                Text(
                    snapshot.segment?.text.orEmpty(),
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.testTag("segmentText"),
                )
            } else {
                Text("Wähle ein Kapitel in der Bibliothek.", style = MaterialTheme.typography.bodyLarge)
            }
            Spacer(Modifier.height(16.dp))
            Timeline(state, snapshot?.markers.orEmpty(), actions::seekTo)
            Controls(state, actions)
            // FlowRow wraps whole chips on narrow screens instead of squeezing labels letter by letter.
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth().testTag("playerChips"),
            ) {
                AssistChip(
                    onClick = actions::cycleSpeed,
                    label = { ChipLabel(formatSpeed(state.speed)) },
                    leadingIcon = { Icon(Icons.Filled.Speed, null) },
                )
                AssistChip(
                    onClick = actions::cycleSleepTimer,
                    label = { ChipLabel(if (state.sleepMinutes > 0) "${state.sleepMinutes} min" else "Timer") },
                    leadingIcon = { Icon(Icons.Filled.Bedtime, null) },
                )
                AssistChip(
                    onClick = actions::bookmark,
                    label = { ChipLabel(if (state.bookmarkCount > 0) "${state.bookmarkCount}" else "Merken") },
                    leadingIcon = { Icon(Icons.Filled.BookmarkAdd, contentDescription = "Lesezeichen setzen") },
                )
                AssistChip(
                    onClick = actions::repeatPassage,
                    label = { ChipLabel("Nochmal") },
                    leadingIcon = { Icon(Icons.Filled.Replay, contentDescription = "Abschnitt wiederholen") },
                )
            }
            val takeaways = snapshot?.keyTakeaways.orEmpty()
            if (takeaways.isNotEmpty()) {
                Spacer(Modifier.height(16.dp))
                KeyTakeaways(takeaways)
            }
            if (snapshot != null) {
                Spacer(Modifier.height(12.dp))
                Text(
                    snapshot.sourceAttribution,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Spacer(Modifier.height(24.dp))
        }
    }
    fullscreen?.let { visual -> FullscreenVisual(visual, resolveImage(visual.image)) { fullscreen = null } }
}

@Composable
private fun VisualPane(
    visual: Visual?,
    resolveImage: (String?) -> File?,
    onOpen: (Visual) -> Unit,
) {
    Card(
        modifier =
            Modifier
                .fillMaxWidth()
                .aspectRatio(16f / 10f)
                .testTag("visualPane"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
    ) {
        Crossfade(targetState = visual, animationSpec = tween(450), label = "visual") { current ->
            Box(
                Modifier
                    .fillMaxSize()
                    .then(if (current != null) Modifier.clickable { onOpen(current) } else Modifier)
                    .semantics { contentDescription = current?.let { "Visualisierung: ${it.title}" } ?: "Keine Visualisierung" },
                contentAlignment = Alignment.Center,
            ) {
                if (current != null) {
                    FileImage(resolveImage(current.image), current.caption.ifBlank { current.title }, Modifier.fillMaxSize()) {
                        Text(current.title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(24.dp))
                    }
                } else {
                    Text("CarLearn", style = MaterialTheme.typography.displaySmall, color = MaterialTheme.colorScheme.primary)
                }
            }
        }
    }
}

@Composable
private fun Timeline(
    state: PlayerUiState,
    markers: List<TimelineMarker>,
    onSeek: (Long) -> Unit,
) {
    val duration = state.durationMs.coerceAtLeast(1)
    var dragging by remember { mutableStateOf<Float?>(null) }
    val markerColor = MaterialTheme.colorScheme.secondary
    Column {
        Canvas(
            Modifier
                .fillMaxWidth()
                .height(10.dp)
                .padding(horizontal = 10.dp)
                .semantics { contentDescription = "${markers.size} Visualisierungen im Kapitel" },
        ) {
            markers.forEach { marker ->
                val x = size.width * (marker.positionMs.toFloat() / duration).coerceIn(0f, 1f)
                drawCircle(markerColor, radius = 4.dp.toPx(), center = Offset(x, size.height / 2))
            }
        }
        Slider(
            value = dragging ?: (state.positionMs.toFloat() / duration).coerceIn(0f, 1f),
            onValueChange = { dragging = it },
            onValueChangeFinished = {
                dragging?.let { onSeek((it * duration).toLong()) }
                dragging = null
            },
            modifier = Modifier.testTag("timeline"),
        )
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(formatTime(state.positionMs), style = MaterialTheme.typography.labelMedium)
            Text(formatTime(state.durationMs), style = MaterialTheme.typography.labelMedium)
        }
    }
}

@Composable
private fun Controls(
    state: PlayerUiState,
    actions: PlayerActions,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp),
        horizontalArrangement = Arrangement.SpaceEvenly,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconButton(onClick = actions::previous) { Icon(Icons.Filled.SkipPrevious, "Vorheriges Kapitel") }
        IconButton(onClick = { actions.seekBy(-15_000) }) { Icon(Icons.Filled.FastRewind, "15 Sekunden zurück") }
        FilledIconButton(
            onClick = actions::togglePlay,
            modifier = Modifier.size(72.dp).testTag("playPause"),
            colors = IconButtonDefaults.filledIconButtonColors(containerColor = MaterialTheme.colorScheme.primary),
        ) {
            Icon(
                if (state.isPlaying) Icons.Filled.Pause else Icons.Filled.PlayArrow,
                contentDescription = if (state.isPlaying) "Pause" else "Abspielen",
                modifier = Modifier.size(40.dp),
            )
        }
        IconButton(onClick = { actions.seekBy(15_000) }) { Icon(Icons.Filled.FastForward, "15 Sekunden vor") }
        IconButton(onClick = actions::next, enabled = state.hasNext) { Icon(Icons.Filled.SkipNext, "Nächstes Kapitel") }
    }
}

@Composable
private fun KeyTakeaways(items: List<String>) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.secondaryContainer)
            .padding(16.dp),
    ) {
        Text("Merksätze", style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.secondary)
        items.forEach { Text("• $it", style = MaterialTheme.typography.bodyLarge, modifier = Modifier.padding(top = 6.dp)) }
    }
}

@Composable
private fun FullscreenVisual(
    visual: Visual,
    file: File?,
    onDismiss: () -> Unit,
) {
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(
            Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .clickable(onClick = onDismiss)
                .padding(16.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text(visual.title, style = MaterialTheme.typography.titleLarge)
            Spacer(Modifier.height(12.dp))
            FileImage(file, visual.caption.ifBlank { visual.title }, Modifier.fillMaxWidth().aspectRatio(16f / 10f))
            if (visual.caption.isNotBlank()) {
                Spacer(Modifier.height(12.dp))
                Text(visual.caption, style = MaterialTheme.typography.bodyLarge)
            }
            visual.sourceUrl?.let {
                Text("Quelle: $it", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

internal fun formatTime(ms: Long): String {
    val total = (ms.coerceAtLeast(0) / 1000).toInt()
    return "%d:%02d".format(total / 60, total % 60)
}

internal fun formatSpeed(speed: Float): String = String.format(Locale.GERMANY, "%.2f", speed).trimEnd('0').trimEnd(',') + "×"

@Composable
private fun ChipLabel(text: String) {
    Text(text, maxLines = 1, softWrap = false, overflow = TextOverflow.Visible)
}

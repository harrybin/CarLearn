package de.harrybin.carlearn.feature.library

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CloudDownload
import androidx.compose.material.icons.filled.FileOpen
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import de.harrybin.carlearn.core.data.ListeningState
import de.harrybin.carlearn.core.designsystem.FileImage
import de.harrybin.carlearn.core.model.Chapter
import de.harrybin.carlearn.core.model.Course
import java.io.File

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibraryScreen(
    courses: List<Course>,
    listening: ListeningState,
    resolveImage: (courseId: String, path: String?) -> File?,
    onPlay: (courseId: String, chapterId: String) -> Unit,
    onImport: () -> Unit,
    message: String? = null,
    onHermes: (() -> Unit)? = null,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("CarLearn") },
                actions = {
                    if (onHermes != null) {
                        IconButton(onClick = onHermes, modifier = Modifier.testTag("hermes-source")) {
                            Icon(Icons.Filled.CloudDownload, contentDescription = "Pakete von Hermes")
                        }
                    }
                },
            )
        },
        floatingActionButton = {
            ExtendedFloatingActionButton(
                onClick = onImport,
                icon = { Icon(Icons.Filled.FileOpen, null) },
                text = { Text("Datei importieren") },
            )
        },
    ) { padding ->
        LazyColumn(
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = padding.calculateTopPadding(), bottom = 96.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.testTag("library"),
        ) {
            if (message != null) {
                item { Text(message, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium) }
            }
            val last = listening.lastPlayed
            val lastCourse = last?.let { l -> courses.firstOrNull { it.id == l.courseId } }
            val lastChapter = lastCourse?.manifest?.chapters?.firstOrNull { it.id == last.chapterId }
            if (last != null && lastCourse != null && lastChapter != null) {
                item { ContinueCard(lastCourse, lastChapter, last.positionMs) { onPlay(lastCourse.id, lastChapter.id) } }
            }
            if (courses.isEmpty()) {
                item {
                    Text(
                        "Noch keine Kurse. Importiere ein .clpkg-Lernpaket, koppel CarLearn Studio oder lade Pakete von Hermes.",
                        style = MaterialTheme.typography.bodyLarge,
                        modifier = Modifier.padding(top = 24.dp),
                    )
                }
            }
            items(courses, key = { it.id }) { course ->
                CourseCard(course, listening, resolveImage(course.id, course.manifest.cover)) { chapterId -> onPlay(course.id, chapterId) }
            }
        }
    }
}

@Composable
private fun ContinueCard(
    course: Course,
    chapter: Chapter,
    positionMs: Long,
    onClick: () -> Unit,
) {
    Card(
        onClick = onClick,
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
        modifier = Modifier.fillMaxWidth().testTag("continue"),
    ) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Filled.PlayCircle, contentDescription = "Weiterhören", modifier = Modifier.size(48.dp))
            Spacer(Modifier.width(16.dp))
            Column(Modifier.weight(1f)) {
                Text("Weiterhören", style = MaterialTheme.typography.labelLarge)
                Text(chapter.title, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(course.manifest.title, style = MaterialTheme.typography.bodySmall)
                Spacer(Modifier.height(6.dp))
                LinearProgressIndicator(progress = { progress(positionMs, chapter.durationMs) }, modifier = Modifier.fillMaxWidth())
            }
        }
    }
}

@Composable
private fun CourseCard(
    course: Course,
    listening: ListeningState,
    cover: File?,
    onChapter: (String) -> Unit,
) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            FileImage(
                cover,
                contentDescription = null,
                modifier = Modifier.size(72.dp).clip(RoundedCornerShape(12.dp)),
                contentScale = ContentScale.Crop,
            )
            Spacer(Modifier.width(16.dp))
            Column(Modifier.weight(1f)) {
                Text(course.manifest.title, style = MaterialTheme.typography.titleLarge)
                Text(
                    "${course.manifest.chapters.size} Kapitel · ${formatDuration(course.manifest.chapters.sumOf { it.durationMs })}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        HorizontalDivider()
        course.manifest.chapters.forEachIndexed { index, chapter ->
            val position = listening.positionFor(course.id, chapter.id)
            Column(
                Modifier
                    .fillMaxWidth()
                    .clickable { onChapter(chapter.id) }
                    .padding(horizontal = 16.dp, vertical = 10.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${index + 1}.", style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary)
                    Spacer(Modifier.width(8.dp))
                    Text(chapter.title, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                    Text(formatDuration(chapter.durationMs), style = MaterialTheme.typography.labelMedium)
                }
                if (position > 0) {
                    LinearProgressIndicator(
                        progress = { progress(position, chapter.durationMs) },
                        modifier = Modifier.fillMaxWidth().padding(top = 6.dp),
                    )
                }
            }
        }
    }
}

internal fun progress(
    positionMs: Long,
    durationMs: Long,
): Float = if (durationMs <= 0) 0f else (positionMs.toFloat() / durationMs).coerceIn(0f, 1f)

internal fun formatDuration(ms: Long): String {
    val minutes = ((ms + 30_000) / 60_000).coerceAtLeast(if (ms > 0) 1 else 0)
    return if (minutes >= 60) "${minutes / 60} h ${minutes % 60} min" else "$minutes min"
}

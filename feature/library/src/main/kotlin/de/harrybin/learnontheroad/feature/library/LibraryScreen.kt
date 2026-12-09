package de.harrybin.learnontheroad.feature.library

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
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CloudDownload
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.FileOpen
import androidx.compose.material.icons.filled.OpenInBrowser
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material3.AlertDialog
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
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import de.harrybin.learnontheroad.core.data.ListeningState
import de.harrybin.learnontheroad.core.designsystem.FileImage
import de.harrybin.learnontheroad.core.model.Chapter
import de.harrybin.learnontheroad.core.model.Course
import java.io.File

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibraryScreen(
    courses: List<Course>,
    listening: ListeningState,
    resolveImage: (courseId: String, path: String?) -> File?,
    onPlay: (courseId: String, chapterId: String) -> Unit,
    onImport: () -> Unit,
    onScan: () -> Unit = {},
    onDelete: (courseId: String) -> Unit = {},
    message: String? = null,
    onHermes: (() -> Unit)? = null,
    onOpenFile: (() -> Unit)? = null,
    pcStatus: String = stringResource(R.string.library_pc_not_paired),
    hermesStatus: String = stringResource(R.string.library_hermes_not_connected),
    onBookmarks: (() -> Unit)? = null,
) {
    var pendingDelete by rememberSaveable { mutableStateOf<String?>(null) }
    var choosingTarget by rememberSaveable { mutableStateOf(false) }
    if (choosingTarget) {
        CreateCourseDialog(
            pcStatus = pcStatus,
            hermesStatus = hermesStatus.takeIf { onHermes != null },
            onPc = {
                choosingTarget = false
                onImport()
            },
            onHermes = {
                choosingTarget = false
                onHermes?.invoke()
            },
            onOpenFile =
                onOpenFile?.let { open ->
                    {
                        choosingTarget = false
                        open()
                    }
                },
            onDismiss = { choosingTarget = false },
        )
    }
    pendingDelete?.let { id ->
        val title = courses.firstOrNull { it.id == id }?.manifest?.title ?: id
        AlertDialog(
            onDismissRequest = { pendingDelete = null },
            title = { Text(stringResource(R.string.library_delete_title)) },
            text = {
                Text(stringResource(R.string.library_delete_text, title))
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        pendingDelete = null
                        onDelete(id)
                    },
                    modifier =
                        Modifier.testTag(
                            "confirmDelete",
                        ),
                ) { Text(stringResource(R.string.library_delete), color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { pendingDelete = null }) { Text(stringResource(R.string.library_cancel)) } },
        )
    }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.library_app_title)) },
                actions = {
                    onBookmarks?.let {
                        TextButton(onClick = it) { Text(stringResource(R.string.library_bookmarks)) }
                    }
                    if (onHermes != null) {
                        IconButton(onClick = onHermes, modifier = Modifier.testTag("hermes-source")) {
                            Icon(Icons.Filled.CloudDownload, contentDescription = stringResource(R.string.library_hermes_action))
                        }
                    }
                    IconButton(onClick = onScan, modifier = Modifier.testTag("scanQr")) {
                        Icon(Icons.Filled.QrCodeScanner, contentDescription = stringResource(R.string.library_scan_action))
                    }
                },
            )
        },
        floatingActionButton = {
            ExtendedFloatingActionButton(
                onClick = { choosingTarget = true },
                icon = { Icon(Icons.Filled.Add, null) },
                text = { Text(stringResource(R.string.library_create_course)) },
                modifier = Modifier.testTag("createCourse"),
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
                        stringResource(R.string.library_empty),
                        style = MaterialTheme.typography.bodyLarge,
                        modifier = Modifier.padding(top = 24.dp),
                    )
                }
            }
            items(courses, key = { it.id }) { course ->
                CourseCard(course, listening, resolveImage(course.id, course.coverArtwork()), { pendingDelete = course.id }) { chapterId ->
                    onPlay(course.id, chapterId)
                }
            }
        }
    }
}

@Composable
private fun CreateCourseDialog(
    pcStatus: String,
    hermesStatus: String?,
    onPc: () -> Unit,
    onHermes: () -> Unit,
    onOpenFile: (() -> Unit)?,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.library_target_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                TargetCard(Icons.Filled.Computer, stringResource(R.string.library_target_pc), pcStatus, "target-pc", onPc)
                if (hermesStatus != null) {
                    TargetCard(
                        Icons.Filled.CloudDownload,
                        stringResource(R.string.library_target_hermes),
                        hermesStatus,
                        "target-hermes",
                        onHermes,
                    )
                }
                if (onOpenFile != null) {
                    TargetCard(
                        Icons.Filled.FileOpen,
                        stringResource(R.string.library_target_file),
                        stringResource(R.string.library_target_file_status),
                        "target-file",
                        onOpenFile,
                    )
                }
                Text(
                    stringResource(R.string.library_target_hint),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        },
        confirmButton = {},
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.library_cancel)) } },
    )
}

@Composable
private fun TargetCard(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    title: String,
    status: String,
    tag: String,
    onClick: () -> Unit,
) {
    Card(onClick = onClick, modifier = Modifier.fillMaxWidth().testTag(tag)) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, contentDescription = null, modifier = Modifier.size(32.dp), tint = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.width(16.dp))
            Column(Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.titleMedium)
                Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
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
            Icon(
                Icons.Filled.PlayCircle,
                contentDescription = stringResource(R.string.library_continue_listening),
                modifier = Modifier.size(48.dp),
            )
            Spacer(Modifier.width(16.dp))
            Column(Modifier.weight(1f)) {
                Text(stringResource(R.string.library_continue_listening), style = MaterialTheme.typography.labelLarge)
                Text(chapter.title, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(course.manifest.displayTitle, style = MaterialTheme.typography.bodySmall)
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
    onDelete: () -> Unit,
    onChapter: (String) -> Unit,
) {
    var chaptersExpanded by rememberSaveable(course.id) { mutableStateOf(false) }
    val chaptersState = stringResource(if (chaptersExpanded) R.string.library_expanded else R.string.library_collapsed)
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
                Text(course.manifest.displayTitle, style = MaterialTheme.typography.titleLarge)
                Text(
                    stringResource(
                        R.string.library_course_summary,
                        pluralStringResource(R.plurals.library_chapters, course.manifest.chapters.size, course.manifest.chapters.size),
                        formatDuration(course.manifest.chapters.sumOf { it.durationMs }),
                    ),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                course.manifest.authoringNotes?.takeIf { it.isNotBlank() }?.let { notes ->
                    Text(
                        stringResource(R.string.library_notes, notes),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            // Phone only: the library never reaches Android Auto, which shows media items without actions.
            course.manifest.openableUrl?.let { url ->
                val uriHandler = LocalUriHandler.current
                IconButton(
                    onClick = { runCatching { uriHandler.openUri(url) } },
                    modifier = Modifier.testTag("openOriginal-${course.id}"),
                ) {
                    Icon(Icons.Filled.OpenInBrowser, contentDescription = stringResource(R.string.library_open_original))
                }
            }
            IconButton(onClick = onDelete, modifier = Modifier.testTag("delete-${course.id}")) {
                Icon(Icons.Filled.Delete, contentDescription = stringResource(R.string.library_delete_course, course.manifest.displayTitle))
            }
        }
        HorizontalDivider()
        TextButton(
            onClick = { chaptersExpanded = !chaptersExpanded },
            modifier =
                Modifier
                    .fillMaxWidth()
                    .testTag("chapters-${course.id}")
                    .semantics { stateDescription = chaptersState },
        ) {
            Text(
                stringResource(
                    if (chaptersExpanded) R.string.library_hide_chapters else R.string.library_show_chapters,
                    course.manifest.chapters.size,
                ),
            )
            Spacer(Modifier.width(8.dp))
            Icon(if (chaptersExpanded) Icons.Filled.ExpandLess else Icons.Filled.ExpandMore, contentDescription = null)
        }
        if (chaptersExpanded) {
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
}

internal fun progress(
    positionMs: Long,
    durationMs: Long,
): Float = if (durationMs <= 0) 0f else (positionMs.toFloat() / durationMs).coerceIn(0f, 1f)

internal fun formatDuration(ms: Long): String {
    val minutes = ((ms + 30_000) / 60_000).coerceAtLeast(if (ms > 0) 1 else 0)
    return if (minutes >= 60) "${minutes / 60} h ${minutes % 60} min" else "$minutes min"
}

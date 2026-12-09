package de.harrybin.learnontheroad.feature.player

import android.content.ActivityNotFoundException
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import de.harrybin.learnontheroad.core.data.Bookmark
import de.harrybin.learnontheroad.core.model.Course
import de.harrybin.learnontheroad.core.model.bookmarkSource
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BookmarksScreen(
    bookmarks: List<Bookmark>,
    courses: List<Course>,
    onPlay: (Bookmark) -> Unit,
    onDelete: (Bookmark) -> Unit,
    onBack: () -> Unit,
    message: String? = null,
) {
    var selected by remember { mutableStateOf<Bookmark?>(null) }
    var browserFailed by remember { mutableStateOf(false) }
    val uriHandler = LocalUriHandler.current
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.bookmarks_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, stringResource(R.string.player_back))
                    }
                },
            )
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier.padding(padding).testTag("bookmarks"),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (message != null) item { Text(message, color = MaterialTheme.colorScheme.error) }
            if (browserFailed) item { Text(stringResource(R.string.bookmarks_browser_failed), color = MaterialTheme.colorScheme.error) }
            if (bookmarks.isEmpty()) item { Text(stringResource(R.string.bookmarks_empty)) }
            items(bookmarks.sortedByDescending { it.createdAt }) { bookmark ->
                val course = courses.firstOrNull { it.id == bookmark.courseId }
                val chapter = course?.manifest?.chapter(bookmark.chapterId)
                Card(Modifier.fillMaxWidth().clickable { selected = bookmark }) {
                    Row(Modifier.padding(16.dp)) {
                        Column(Modifier.weight(1f)) {
                            Text(course?.manifest?.displayTitle ?: bookmark.courseId, style = MaterialTheme.typography.titleMedium)
                            Text(chapter?.title ?: bookmark.chapterId)
                            Text(bookmarkTime(bookmark.positionMs))
                        }
                        IconButton(onClick = { onDelete(bookmark) }) {
                            Icon(
                                Icons.Filled.Delete,
                                stringResource(
                                    R.string.bookmarks_delete,
                                    chapter?.title ?: bookmark.chapterId,
                                    bookmarkTime(bookmark.positionMs),
                                ),
                            )
                        }
                    }
                }
            }
        }
    }
    selected?.takeIf { it in bookmarks }?.let { bookmark ->
        val course = courses.firstOrNull { it.id == bookmark.courseId }
        val chapter = course?.manifest?.chapter(bookmark.chapterId)
        val source = course?.bookmarkSource(bookmark.chapterId, bookmark.positionMs)
        AlertDialog(
            onDismissRequest = { selected = null },
            title = { Text(chapter?.title ?: bookmark.chapterId) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(bookmarkTime(bookmark.positionMs))
                    if (chapter == null) Text(stringResource(R.string.bookmarks_audio_missing))
                    Text(
                        stringResource(
                            when {
                                source == null -> R.string.bookmarks_source_missing
                                source.courseFallback -> R.string.bookmarks_source_fallback
                                else -> R.string.bookmarks_source_exact
                            },
                        ),
                    )
                    source?.let { Text(it.url, style = MaterialTheme.typography.bodySmall) }
                    TextButton(
                        enabled = chapter != null,
                        onClick = {
                            selected = null
                            onPlay(bookmark)
                        },
                        modifier = Modifier.testTag("bookmark-play"),
                    ) { Text(stringResource(R.string.bookmarks_play)) }
                    TextButton(
                        enabled = source != null,
                        onClick = {
                            if (source != null) {
                                browserFailed = false
                                try {
                                    uriHandler.openUri(source.url)
                                } catch (_: ActivityNotFoundException) {
                                    browserFailed = true
                                } catch (_: IllegalArgumentException) {
                                    browserFailed = true
                                } catch (_: SecurityException) {
                                    browserFailed = true
                                }
                                selected = null
                            }
                        },
                        modifier = Modifier.testTag("bookmark-source"),
                    ) {
                        Text(
                            stringResource(
                                if (source?.courseFallback ==
                                    true
                                ) {
                                    R.string.bookmarks_open_course
                                } else {
                                    R.string.bookmarks_open_source
                                },
                            ),
                        )
                    }
                }
            },
            confirmButton = { TextButton(onClick = { selected = null }) { Text(stringResource(R.string.bookmarks_close)) } },
        )
    }
}

private fun bookmarkTime(positionMs: Long): String {
    val seconds = positionMs.coerceAtLeast(0) / 1000
    return String.format(Locale.ROOT, "%d:%02d:%02d", seconds / 3600, seconds / 60 % 60, seconds % 60)
}

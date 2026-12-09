package de.harrybin.learnontheroad.feature.player

import android.app.Application
import android.content.ComponentName
import android.os.Bundle
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.MediaItem
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionCommand
import androidx.media3.session.SessionToken
import de.harrybin.learnontheroad.core.data.Bookmark
import de.harrybin.learnontheroad.core.playback.BrowseTree
import de.harrybin.learnontheroad.core.playback.LearnOnTheRoadGraph
import de.harrybin.learnontheroad.core.playback.LearnOnTheRoadPlaybackService
import de.harrybin.learnontheroad.core.playback.PlaybackCommands
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.guava.await
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.File

data class PlayerUiState(
    val connected: Boolean = false,
    val courseId: String? = null,
    val chapterId: String? = null,
    val snapshot: ChapterSnapshot? = null,
    val isPlaying: Boolean = false,
    val positionMs: Long = 0,
    val durationMs: Long = 0,
    val speed: Float = 1f,
    val sleepMinutes: Int = 0,
    val hasNext: Boolean = false,
    val hasPrevious: Boolean = false,
    val bookmarkCount: Int = 0,
)

/** Connects to [LearnOnTheRoadPlaybackService] through a MediaController and exposes UI state. */
class PlayerViewModel(
    application: Application,
) : AndroidViewModel(application),
    PlayerActions {
    private val graph = LearnOnTheRoadGraph.get(application)
    private val snapshotter = ChapterSnapshotter()
    private var controller: MediaController? = null
    private var pending: (MediaController.() -> Unit)? = null
    private var sleepDeadline = 0L

    private val _state = MutableStateFlow(PlayerUiState())
    val state: StateFlow<PlayerUiState> = _state.asStateFlow()

    init {
        val token = SessionToken(application, ComponentName(application, LearnOnTheRoadPlaybackService::class.java))
        val future = MediaController.Builder(application, token).buildAsync()
        viewModelScope.launch {
            val c = runCatching { future.await() }.getOrNull() ?: return@launch
            controller = c
            pending?.invoke(c)
            pending = null
            while (isActive) {
                refresh(c)
                delay(POLL_MS)
            }
        }
    }

    fun play(
        courseId: String,
        chapterId: String,
    ) = withController {
        val id = BrowseTree.chapterNodeId(courseId, chapterId)
        if (currentMediaItem?.mediaId != id) {
            setMediaItem(MediaItem.Builder().setMediaId(id).build())
            prepare()
        }
        play()
    }

    fun playBookmark(bookmark: Bookmark) =
        withController {
            navigateToBookmark(
                bookmark,
                currentMediaItem?.mediaId,
                select = { id, position ->
                    setMediaItem(MediaItem.Builder().setMediaId(id).build(), position)
                    prepare()
                },
                seek = { position -> seekTo(position) },
                play = { play() },
            )
        }

    override fun togglePlay() =
        withController {
            if (isPlaying) {
                pause()
            } else {
                if (playbackState == Player.STATE_ENDED) seekTo(0)
                play()
            }
        }

    override fun seekBy(deltaMs: Long) = withController { seekTo((currentPosition + deltaMs).coerceIn(0, duration.coerceAtLeast(0))) }

    override fun seekTo(positionMs: Long) = withController { seekTo(positionMs) }

    override fun next() = withController { if (hasNextMediaItem()) seekToNextMediaItem() }

    override fun previous() = withController { if (hasPreviousMediaItem()) seekToPreviousMediaItem() else seekTo(0) }

    override fun cycleSpeed() =
        withController {
            val next = SPEEDS.firstOrNull { it > playbackParameters.speed + 0.01f } ?: SPEEDS.first()
            setPlaybackSpeed(next)
        }

    override fun bookmark() = withController { sendCustomCommand(SessionCommand(PlaybackCommands.BOOKMARK, Bundle.EMPTY), Bundle.EMPTY) }

    override fun repeatPassage() =
        withController {
            sendCustomCommand(SessionCommand(PlaybackCommands.REPEAT_PASSAGE, Bundle.EMPTY), Bundle.EMPTY)
        }

    override fun cycleSleepTimer() =
        withController {
            val current = _state.value.sleepMinutes
            val next = SLEEP_STEPS.firstOrNull { it > current } ?: 0
            sleepDeadline = if (next > 0) System.currentTimeMillis() + next * 60_000L else 0L
            val args = Bundle().apply { putInt(PlaybackCommands.EXTRA_MINUTES, next) }
            sendCustomCommand(SessionCommand(PlaybackCommands.SLEEP_TIMER, Bundle.EMPTY), args)
            _state.value = _state.value.copy(sleepMinutes = next)
        }

    fun resolveImage(path: String?): File? {
        val courseId = _state.value.courseId ?: return null
        return path?.let { graph.repository.resolve(courseId, it) }
    }

    private fun withController(action: MediaController.() -> Unit) {
        val c = controller
        if (c != null) {
            c.action()
            refresh(c)
        } else {
            pending = action
        }
    }

    private fun refresh(c: MediaController) {
        val ids = c.currentMediaItem?.mediaId?.let(BrowseTree::parseChapterId)
        val course = ids?.let { graph.repository.course(it.first) }
        val position = c.currentPosition
        val snapshot = if (course != null) snapshotter.snapshot(course, ids.second, position) else null
        val remainingSleep =
            if (sleepDeadline > 0) {
                val left = sleepDeadline - System.currentTimeMillis()
                if (left <= 0) 0 else ((left + 59_999) / 60_000).toInt()
            } else {
                0
            }
        if (remainingSleep == 0) sleepDeadline = 0
        _state.value =
            PlayerUiState(
                connected = true,
                courseId = ids?.first,
                chapterId = ids?.second,
                snapshot = snapshot,
                isPlaying = c.isPlaying,
                positionMs = position,
                durationMs = c.duration.takeIf { it > 0 } ?: snapshot?.durationMs ?: 0,
                speed = c.playbackParameters.speed,
                sleepMinutes = remainingSleep,
                hasNext = c.hasNextMediaItem(),
                hasPrevious = c.hasPreviousMediaItem(),
                bookmarkCount =
                    graph.listening.state.value.bookmarks
                        .count { ids != null && it.courseId == ids.first && it.chapterId == ids.second },
            )
    }

    override fun onCleared() {
        controller?.release()
        controller = null
    }

    companion object {
        private const val POLL_MS = 200L
        val SPEEDS = listOf(0.8f, 1f, 1.25f, 1.5f, 1.75f, 2f)
        private val SLEEP_STEPS = listOf(15, 30, 45, 60)
    }
}

package de.harrybin.learnontheroad.core.playback

import android.app.PendingIntent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.CommandButton
import androidx.media3.session.LibraryResult
import androidx.media3.session.MediaLibraryService
import androidx.media3.session.MediaSession
import androidx.media3.session.SessionCommand
import androidx.media3.session.SessionError
import androidx.media3.session.SessionResult
import com.google.common.collect.ImmutableList
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.launch

/**
 * Media3 library service: plays chapters on the phone and exposes the browse tree to Android Auto.
 * While playing, the session artwork follows the active cue's "driving visual" (ADR 003).
 */
@OptIn(UnstableApi::class)
class LearnOnTheRoadPlaybackService : MediaLibraryService() {
    private lateinit var graph: LearnOnTheRoadGraph
    private lateinit var player: ExoPlayer
    private var session: MediaLibrarySession? = null
    private val handler = Handler(Looper.getMainLooper())
    private val engines = mutableMapOf<String, CueEngine>()
    private var lastSavedAt = 0L
    private val scope = MainScope()
    private var courseWatch: Job? = null

    private val tick =
        object : Runnable {
            override fun run() {
                onTick()
                if (player.isPlaying) handler.postDelayed(this, TICK_MS)
            }
        }
    private val sleep = Runnable { player.pause() }

    override fun onCreate() {
        super.onCreate()
        graph = LearnOnTheRoadGraph.get(this)
        player =
            ExoPlayer
                .Builder(this)
                .setAudioAttributes(
                    AudioAttributes
                        .Builder()
                        .setUsage(C.USAGE_MEDIA)
                        .setContentType(C.AUDIO_CONTENT_TYPE_SPEECH)
                        .build(),
                    true,
                ).setHandleAudioBecomingNoisy(true)
                .setSeekBackIncrementMs(PlaybackCommands.SEEK_INCREMENT_MS)
                .setSeekForwardIncrementMs(PlaybackCommands.SEEK_INCREMENT_MS)
                .build()
        player.addListener(PlayerListener())
        val builder = MediaLibrarySession.Builder(this, player, LibraryCallback()).setMediaButtonPreferences(buttons())
        packageManager.getLaunchIntentForPackage(packageName)?.let { launch ->
            builder.setSessionActivity(PendingIntent.getActivity(this, 0, launch, PendingIntent.FLAG_IMMUTABLE))
        }
        session = builder.build()
        courseWatch =
            scope.launch {
                graph.repository.courses
                    .drop(1)
                    .collect { courses -> onCoursesChanged(courses.map { it.id }.toSet()) }
            }
    }

    private fun onCoursesChanged(installed: Set<String>) {
        val playingCourse = player.currentMediaItem?.let { BrowseTree.parseChapterId(it.mediaId)?.first }
        if (playingCourse != null && playingCourse !in installed) {
            player.stop()
            player.clearMediaItems()
        }
        engines.keys.retainAll { key -> BrowseTree.parseChapterId(key)?.first in installed }
        session?.let { s ->
            s.notifyChildrenChanged(BrowseTree.ROOT, 2, null)
            s.notifyChildrenChanged(BrowseTree.COURSES, installed.size, null)
            s.notifyChildrenChanged(BrowseTree.CONTINUE, 1, null)
        }
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaLibrarySession? = session

    override fun onTaskRemoved(rootIntent: android.content.Intent?) {
        if (!player.playWhenReady || player.mediaItemCount == 0) stopSelf()
    }

    override fun onDestroy() {
        courseWatch?.cancel()
        savePosition()
        handler.removeCallbacksAndMessages(null)
        session?.release()
        session = null
        player.release()
        super.onDestroy()
    }

    private fun buttons(): ImmutableList<CommandButton> =
        ImmutableList.of(
            CommandButton
                .Builder(CommandButton.ICON_SKIP_BACK_15)
                .setDisplayName(getString(R.string.playback_rewind_15))
                .setPlayerCommand(Player.COMMAND_SEEK_BACK)
                .setSlots(CommandButton.SLOT_BACK)
                .build(),
            CommandButton
                .Builder(CommandButton.ICON_BOOKMARK_UNFILLED)
                .setDisplayName(getString(R.string.playback_bookmark))
                .setSessionCommand(SessionCommand(PlaybackCommands.BOOKMARK, Bundle.EMPTY))
                .setSlots(CommandButton.SLOT_OVERFLOW)
                .build(),
            CommandButton
                .Builder(CommandButton.ICON_REPEAT_ONE)
                .setDisplayName(getString(R.string.playback_repeat_key_point))
                .setSessionCommand(SessionCommand(PlaybackCommands.REPEAT_PASSAGE, Bundle.EMPTY))
                .setSlots(CommandButton.SLOT_OVERFLOW)
                .build(),
        )

    private fun tree(): BrowseTree =
        BrowseTree(
            graph.repository.courses.value,
            graph.listening.state.value,
            BrowseLabels(getString(R.string.playback_continue_listening), getString(R.string.playback_courses)),
        )

    private fun BrowseNode.toMediaItem(): MediaItem {
        val metadata =
            MediaMetadata
                .Builder()
                .setTitle(title)
                .setSubtitle(subtitle)
                .setArtist(subtitle)
                .setIsBrowsable(!playable)
                .setIsPlayable(playable)
                .setMediaType(
                    when {
                        playable -> MediaMetadata.MEDIA_TYPE_AUDIO_BOOK_CHAPTER
                        courseId != null -> MediaMetadata.MEDIA_TYPE_AUDIO_BOOK
                        else -> MediaMetadata.MEDIA_TYPE_FOLDER_MIXED
                    },
                ).setArtworkUri(artworkUri(courseId, artworkPath))
                .setDurationMs(durationMs)
                .build()
        val builder = MediaItem.Builder().setMediaId(id).setMediaMetadata(metadata)
        if (playable && courseId != null && chapterId != null) {
            val audio =
                graph.repository
                    .course(courseId)
                    ?.manifest
                    ?.chapter(chapterId)
                    ?.audio
            audio?.let { graph.repository.resolve(courseId, it) }?.let { builder.setUri(Uri.fromFile(it)) }
        }
        return builder.build()
    }

    private fun artworkUri(
        courseId: String?,
        path: String?,
    ): Uri? = if (courseId != null && path != null) ArtworkProvider.uri(graph.artworkAuthority, courseId, path) else null

    private fun resolvePlayable(item: MediaItem): BrowseNode? {
        val tree = tree()
        val query = item.requestMetadata.searchQuery
        return when {
            item.mediaId.isNotEmpty() -> tree.item(item.mediaId)?.takeIf { it.playable }
            query != null -> tree.search(query).firstOrNull()
            else -> null
        }
    }

    private fun onTick() {
        val item = player.currentMediaItem ?: return
        val (courseId, chapterId) = BrowseTree.parseChapterId(item.mediaId) ?: return
        val course = graph.repository.course(courseId) ?: return
        val engine = engines.getOrPut(item.mediaId) { CueEngine(course.cues.forChapter(chapterId)) }
        val visual = engine.activeAt(player.currentPosition)?.let { course.manifest.visual(it.visualId) }
        // Compare with the item itself, not a cached key: re-setting the same chapter (e.g. via
        // "Weiterhören") creates a fresh MediaItem without cue artwork at an unchanged cue.
        val artwork = artworkUri(courseId, visual?.drivingImage ?: course.coverArtwork(chapterId))
        if (item.mediaMetadata.artworkUri != artwork) {
            val metadata =
                item.mediaMetadata
                    .buildUpon()
                    .setArtworkUri(artwork)
                    .build()
            player.replaceMediaItem(player.currentMediaItemIndex, item.buildUpon().setMediaMetadata(metadata).build())
        }
        val now = System.currentTimeMillis()
        if (now - lastSavedAt > SAVE_INTERVAL_MS) savePosition()
    }

    private fun savePosition() {
        val item = player.currentMediaItem ?: return
        val (courseId, chapterId) = BrowseTree.parseChapterId(item.mediaId) ?: return
        // A course deleted during playback must not regain a resume position.
        if (graph.repository.course(courseId) == null) return
        lastSavedAt = System.currentTimeMillis()
        val before = graph.listening.state.value.lastPlayed
        graph.listening.savePosition(courseId, chapterId, player.currentPosition)
        if (before?.courseId != courseId || before.chapterId != chapterId) {
            // Android Auto caches browse results; without this, "Weiterhören" stays stale.
            session?.notifyChildrenChanged(BrowseTree.CONTINUE, 1, null)
        }
    }

    private inner class PlayerListener : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) {
            handler.removeCallbacks(tick)
            if (isPlaying) handler.post(tick) else savePosition()
        }

        override fun onMediaItemTransition(
            mediaItem: MediaItem?,
            reason: Int,
        ) = onTick()

        override fun onPositionDiscontinuity(
            oldPosition: Player.PositionInfo,
            newPosition: Player.PositionInfo,
            reason: Int,
        ) = onTick()
    }

    private inner class LibraryCallback : MediaLibrarySession.Callback {
        override fun onConnect(
            session: MediaSession,
            controller: MediaSession.ControllerInfo,
        ): MediaSession.ConnectionResult {
            val commands =
                MediaSession.ConnectionResult.DEFAULT_SESSION_AND_LIBRARY_COMMANDS
                    .buildUpon()
                    .add(SessionCommand(PlaybackCommands.BOOKMARK, Bundle.EMPTY))
                    .add(SessionCommand(PlaybackCommands.REPEAT_PASSAGE, Bundle.EMPTY))
                    .add(SessionCommand(PlaybackCommands.SLEEP_TIMER, Bundle.EMPTY))
                    .build()
            return MediaSession.ConnectionResult
                .AcceptedResultBuilder(session, controller)
                .setAvailableSessionCommands(commands)
                .build()
        }

        override fun onGetLibraryRoot(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            params: LibraryParams?,
        ): ListenableFuture<LibraryResult<MediaItem>> = Futures.immediateFuture(LibraryResult.ofItem(tree().root().toMediaItem(), params))

        override fun onGetChildren(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            parentId: String,
            page: Int,
            pageSize: Int,
            params: LibraryParams?,
        ): ListenableFuture<LibraryResult<ImmutableList<MediaItem>>> {
            val children = tree().children(parentId) ?: return Futures.immediateFuture(LibraryResult.ofError(SessionError.ERROR_BAD_VALUE))
            return Futures.immediateFuture(LibraryResult.ofItemList(paged(children, page, pageSize).map { it.toMediaItem() }, params))
        }

        override fun onGetItem(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            mediaId: String,
        ): ListenableFuture<LibraryResult<MediaItem>> {
            val node = tree().item(mediaId) ?: return Futures.immediateFuture(LibraryResult.ofError(SessionError.ERROR_BAD_VALUE))
            return Futures.immediateFuture(LibraryResult.ofItem(node.toMediaItem(), null))
        }

        override fun onSearch(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            query: String,
            params: LibraryParams?,
        ): ListenableFuture<LibraryResult<Void>> {
            session.notifySearchResultChanged(browser, query, tree().search(query).size, params)
            return Futures.immediateFuture(LibraryResult.ofVoid())
        }

        override fun onGetSearchResult(
            session: MediaLibrarySession,
            browser: MediaSession.ControllerInfo,
            query: String,
            page: Int,
            pageSize: Int,
            params: LibraryParams?,
        ): ListenableFuture<LibraryResult<ImmutableList<MediaItem>>> =
            Futures.immediateFuture(LibraryResult.ofItemList(paged(tree().search(query), page, pageSize).map { it.toMediaItem() }, params))

        override fun onSetMediaItems(
            mediaSession: MediaSession,
            controller: MediaSession.ControllerInfo,
            mediaItems: MutableList<MediaItem>,
            startIndex: Int,
            startPositionMs: Long,
        ): ListenableFuture<MediaSession.MediaItemsWithStartPosition> {
            val nodes = mediaItems.mapNotNull(::resolvePlayable)
            if (nodes.size == 1) {
                // A single chapter (tap in Auto, voice search, phone UI) queues the whole course.
                val target = nodes.single()
                val queue = tree().queueFor(target.id)
                val index = queue.indexOfFirst { it.id == target.id }.coerceAtLeast(0)
                val position =
                    if (startPositionMs == C.TIME_UNSET) {
                        graph.listening.state.value
                            .positionFor(target.courseId!!, target.chapterId!!)
                    } else {
                        startPositionMs
                    }
                return Futures.immediateFuture(
                    MediaSession.MediaItemsWithStartPosition(queue.map { it.toMediaItem() }, index, position),
                )
            }
            return Futures.immediateFuture(
                MediaSession.MediaItemsWithStartPosition(nodes.map { it.toMediaItem() }, startIndex.coerceAtLeast(0), startPositionMs),
            )
        }

        override fun onAddMediaItems(
            mediaSession: MediaSession,
            controller: MediaSession.ControllerInfo,
            mediaItems: MutableList<MediaItem>,
        ): ListenableFuture<MutableList<MediaItem>> =
            Futures.immediateFuture(
                mediaItems
                    .mapNotNull(::resolvePlayable)
                    .map {
                        it.toMediaItem()
                    }.toMutableList(),
            )

        override fun onPlaybackResumption(
            mediaSession: MediaSession,
            controller: MediaSession.ControllerInfo,
            isForPlayback: Boolean,
        ): ListenableFuture<MediaSession.MediaItemsWithStartPosition> {
            val last = graph.listening.state.value.lastPlayed
            val target = last?.let { tree().item(BrowseTree.chapterNodeId(it.courseId, it.chapterId)) }
            if (last == null || target == null) {
                return Futures.immediateFailedFuture(UnsupportedOperationException("nothing to resume"))
            }
            val queue = tree().queueFor(target.id)
            return Futures.immediateFuture(
                MediaSession.MediaItemsWithStartPosition(
                    queue.map { it.toMediaItem() },
                    queue.indexOfFirst { it.id == target.id }.coerceAtLeast(0),
                    last.positionMs,
                ),
            )
        }

        override fun onCustomCommand(
            session: MediaSession,
            controller: MediaSession.ControllerInfo,
            customCommand: SessionCommand,
            args: Bundle,
        ): ListenableFuture<SessionResult> {
            val item = player.currentMediaItem
            val ids = item?.let { BrowseTree.parseChapterId(it.mediaId) }
            when (customCommand.customAction) {
                PlaybackCommands.BOOKMARK -> {
                    ids ?: return Futures.immediateFuture(SessionResult(SessionError.ERROR_INVALID_STATE))
                    graph.listening.addBookmark(ids.first, ids.second, player.currentPosition)
                }
                PlaybackCommands.REPEAT_PASSAGE -> {
                    val start =
                        item
                            ?.mediaId
                            ?.let { engines[it] }
                            ?.activeAt(player.currentPosition)
                            ?.startMs
                    player.seekTo(start ?: (player.currentPosition - PlaybackCommands.SEEK_INCREMENT_MS).coerceAtLeast(0))
                }
                PlaybackCommands.SLEEP_TIMER -> {
                    handler.removeCallbacks(sleep)
                    val minutes = args.getInt(PlaybackCommands.EXTRA_MINUTES, 0)
                    if (minutes > 0) handler.postDelayed(sleep, minutes * 60_000L)
                }
                else -> return Futures.immediateFuture(SessionResult(SessionError.ERROR_NOT_SUPPORTED))
            }
            return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
        }
    }

    companion object {
        private const val TICK_MS = 250L
        private const val SAVE_INTERVAL_MS = 5_000L

        internal fun <T> paged(
            items: List<T>,
            page: Int,
            pageSize: Int,
        ): List<T> {
            if (pageSize <= 0 || pageSize == Int.MAX_VALUE) return items
            val from = (page.toLong() * pageSize).coerceAtMost(items.size.toLong()).toInt()
            return items.subList(from, (from + pageSize).coerceAtMost(items.size))
        }
    }
}

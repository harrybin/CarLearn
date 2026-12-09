package de.harrybin.learnontheroad.core.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.File
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption

@Serializable
data class ListeningPosition(
    val courseId: String,
    val chapterId: String,
    val positionMs: Long,
    val updatedAt: Long,
)

@Serializable
data class Bookmark(
    val courseId: String,
    val chapterId: String,
    val positionMs: Long,
    val createdAt: Long,
)

@Serializable
data class ListeningState(
    val positions: List<ListeningPosition> = emptyList(),
    val bookmarks: List<Bookmark> = emptyList(),
) {
    /** Most recently played chapter ("Weiterhören"). */
    val lastPlayed: ListeningPosition? get() = positions.maxByOrNull { it.updatedAt }

    fun positionFor(
        courseId: String,
        chapterId: String,
    ): Long = positions.firstOrNull { it.courseId == courseId && it.chapterId == chapterId }?.positionMs ?: 0L
}

/** Persists resume positions and bookmarks as a small JSON file (atomic write). */
class ListeningStore(
    private val file: File,
    private val clock: () -> Long = System::currentTimeMillis,
) {
    private val json = Json { ignoreUnknownKeys = true }
    private val _state = MutableStateFlow(load())
    val state: StateFlow<ListeningState> = _state.asStateFlow()

    private fun load(): ListeningState =
        runCatching { json.decodeFromString<ListeningState>(file.readText()) }.getOrDefault(ListeningState())

    @Synchronized
    fun savePosition(
        courseId: String,
        chapterId: String,
        positionMs: Long,
    ) {
        val others = _state.value.positions.filterNot { it.courseId == courseId && it.chapterId == chapterId }
        update(_state.value.copy(positions = others + ListeningPosition(courseId, chapterId, positionMs.coerceAtLeast(0), clock())))
    }

    @Synchronized
    fun addBookmark(
        courseId: String,
        chapterId: String,
        positionMs: Long,
    ): Bookmark {
        val bookmark = Bookmark(courseId, chapterId, positionMs.coerceAtLeast(0), clock())
        update(_state.value.copy(bookmarks = _state.value.bookmarks + bookmark))
        return bookmark
    }

    @Synchronized
    fun removeBookmark(bookmark: Bookmark) {
        update(_state.value.copy(bookmarks = _state.value.bookmarks - bookmark))
    }

    /** Drops all resume positions and bookmarks of a deleted course. */
    @Synchronized
    fun removeCourse(courseId: String) {
        val current = _state.value
        update(
            current.copy(
                positions = current.positions.filterNot { it.courseId == courseId },
                bookmarks = current.bookmarks.filterNot { it.courseId == courseId },
            ),
        )
    }

    private fun update(newState: ListeningState) {
        file.parentFile?.mkdirs()
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.writeText(json.encodeToString(ListeningState.serializer(), newState))
        try {
            Files.move(tmp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
        } catch (_: AtomicMoveNotSupportedException) {
            Files.move(tmp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING)
        }
        _state.value = newState
    }
}

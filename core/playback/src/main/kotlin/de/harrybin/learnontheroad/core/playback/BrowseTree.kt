package de.harrybin.learnontheroad.core.playback

import de.harrybin.learnontheroad.core.data.ListeningState
import de.harrybin.learnontheroad.core.model.Course

/** Framework-free node of the Android Auto browse tree; converted to MediaItems by the service. */
data class BrowseNode(
    val id: String,
    val title: String,
    val subtitle: String = "",
    val playable: Boolean = false,
    val courseId: String? = null,
    val chapterId: String? = null,
    /** Package-relative image path within [courseId]. */
    val artworkPath: String? = null,
    val durationMs: Long? = null,
)

/** Localized titles of the fixed browse nodes; defaults are the German fallback texts. */
data class BrowseLabels(
    val continueListening: String = "Weiterhören",
    val courses: String = "Kurse",
)

/**
 * Browse hierarchy: root → "Weiterhören" (last played chapter) and "Kurse" → course → chapters.
 *
 * IDs: `root`, `continue`, `courses`, `course/<courseId>`, `chapter/<courseId>/<chapterId>`.
 */
class BrowseTree(
    private val courses: List<Course>,
    private val listening: ListeningState = ListeningState(),
    private val labels: BrowseLabels = BrowseLabels(),
) {
    fun root(): BrowseNode = BrowseNode(ROOT, "LearnOnTheRoad")

    fun children(parentId: String): List<BrowseNode>? =
        when {
            parentId == ROOT -> listOf(BrowseNode(CONTINUE, labels.continueListening), BrowseNode(COURSES, labels.courses))
            parentId == CONTINUE -> listOfNotNull(continueNode())
            parentId == COURSES -> courses.map(::courseNode)
            parentId.startsWith(COURSE_PREFIX) -> courseById(parentId.removePrefix(COURSE_PREFIX))?.let(::chapterNodes)
            else -> null
        }

    fun item(id: String): BrowseNode? =
        when {
            id == ROOT -> root()
            id == CONTINUE || id == COURSES -> children(ROOT)?.first { it.id == id }
            id.startsWith(COURSE_PREFIX) -> courseById(id.removePrefix(COURSE_PREFIX))?.let(::courseNode)
            id.startsWith(CHAPTER_PREFIX) -> parseChapterId(id)?.let { (c, ch) -> chapterNode(c, ch) }
            else -> null
        }

    /** Chapters of the course containing [chapterNodeId], in order (the playback queue). */
    fun queueFor(chapterNodeId: String): List<BrowseNode> {
        val (courseId, _) = parseChapterId(chapterNodeId) ?: return emptyList()
        return courseById(courseId)?.let(::chapterNodes).orEmpty()
    }

    /**
     * Voice search ("Spiele Kapitel 3 in LearnOnTheRoad"): matches chapter and course titles, chapter
     * numbers ("kapitel 3") and returns playable chapters, best match first.
     */
    fun search(query: String): List<BrowseNode> {
        val normalized = query.trim().lowercase()
        val all = courses.flatMap(::chapterNodes)
        if (normalized.isEmpty()) return listOfNotNull(continueNode()).ifEmpty { all.take(1) }
        val number =
            CHAPTER_NUMBER
                .find(normalized)
                ?.groupValues
                ?.get(1)
                ?.toIntOrNull()
        val words = normalized.split(WHITESPACE).filter { it.length > 2 && it !in STOP_WORDS }
        return all
            .mapNotNull { node ->
                val course = courseById(node.courseId!!)!!
                val index = course.manifest.chapters.indexOfFirst { it.id == node.chapterId } + 1
                val haystack = "${node.title} ${course.manifest.displayTitle} ${course.manifest.officialTitle.orEmpty()}".lowercase()
                var score = words.count { it in haystack }
                if (number != null && number == index) score += 10
                if (normalized in haystack) score += 5
                (node to score).takeIf { score > 0 }
            }.sortedByDescending { it.second }
            .map { it.first }
    }

    private fun continueNode(): BrowseNode? {
        val last = listening.lastPlayed ?: return null
        return chapterNode(last.courseId, last.chapterId)?.copy(subtitle = labels.continueListening)
    }

    private fun courseById(id: String): Course? = courses.firstOrNull { it.id == id }

    private fun courseNode(course: Course) =
        BrowseNode(
            id = COURSE_PREFIX + course.id,
            title = course.manifest.displayTitle,
            subtitle = course.manifest.subtitle,
            courseId = course.id,
            artworkPath = course.coverArtwork(),
        )

    private fun chapterNodes(course: Course): List<BrowseNode> = course.manifest.chapters.mapNotNull { chapterNode(course.id, it.id) }

    private fun chapterNode(
        courseId: String,
        chapterId: String,
    ): BrowseNode? {
        val course = courseById(courseId) ?: return null
        val chapter = course.manifest.chapter(chapterId) ?: return null
        return BrowseNode(
            id = chapterNodeId(courseId, chapterId),
            title = chapter.title,
            subtitle = course.manifest.displayTitle,
            playable = true,
            courseId = courseId,
            chapterId = chapterId,
            artworkPath = course.coverArtwork(chapterId),
            durationMs = chapter.durationMs,
        )
    }

    companion object {
        const val ROOT = "root"
        const val CONTINUE = "continue"
        const val COURSES = "courses"
        const val COURSE_PREFIX = "course/"
        const val CHAPTER_PREFIX = "chapter/"

        private val CHAPTER_NUMBER = Regex("""(?:kapitel|chapter|teil|lektion)\s+(\d+)""")
        private val WHITESPACE = Regex("""\s+""")
        private val STOP_WORDS =
            setOf(
                "spiele",
                "spiel",
                "play",
                "learnontheroad",
                "learn",
                "on",
                "the",
                "road",
                "carlearn",
                "von",
                "der",
                "die",
                "das",
                "und",
                "in",
                "kapitel",
                "chapter",
            )

        fun chapterNodeId(
            courseId: String,
            chapterId: String,
        ): String = "$CHAPTER_PREFIX$courseId/$chapterId"

        fun parseChapterId(id: String): Pair<String, String>? {
            if (!id.startsWith(CHAPTER_PREFIX)) return null
            val parts = id.removePrefix(CHAPTER_PREFIX).split('/')
            return if (parts.size == 2 && parts.all { it.isNotEmpty() }) parts[0] to parts[1] else null
        }
    }
}

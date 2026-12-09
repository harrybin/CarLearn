package de.harrybin.learnontheroad.feature.player

import de.harrybin.learnontheroad.core.data.Bookmark
import de.harrybin.learnontheroad.core.playback.BrowseTree

internal fun navigateToBookmark(
    bookmark: Bookmark,
    currentMediaId: String?,
    select: (String, Long) -> Unit,
    seek: (Long) -> Unit,
    play: () -> Unit,
) {
    val position = bookmark.positionMs.coerceAtLeast(0)
    val targetId = BrowseTree.chapterNodeId(bookmark.courseId, bookmark.chapterId)
    if (currentMediaId == targetId) seek(position) else select(targetId, position)
    play()
}

package de.harrybin.learnontheroad.core.model

import java.net.URI

object WebSourceUrl {
    fun isSafe(url: String): Boolean {
        if (url.length > 2048 || url.any { it.isWhitespace() || it.isISOControl() || it in "<>\"'\\\\" }) return false
        val uri =
            try {
                URI(url)
            } catch (_: java.net.URISyntaxException) {
                return false
            }
        return uri.scheme in setOf("https", "http") && !uri.host.isNullOrBlank() && uri.rawUserInfo == null
    }
}

data class BookmarkSource(
    val url: String,
    val courseFallback: Boolean,
)

/** Only sources attached to the saved passage may be presented as passage sources. */
fun Course.bookmarkSource(
    chapterId: String,
    positionMs: Long,
): BookmarkSource? {
    val chapter = manifest.chapter(chapterId) ?: return null
    val segment = chapter.segments.lastOrNull { positionMs >= it.startMs && positionMs < it.endMs }
    segment?.sourceUrl?.takeIf(WebSourceUrl::isSafe)?.let { return BookmarkSource(it, false) }
    val passageUrls =
        if (segment != null) {
            manifest.visuals.filter { segment.id in it.segmentIds }.mapNotNull { it.sourceUrl }
        } else {
            cues
                .forChapter(chapterId)
                .lastOrNull { positionMs >= it.startMs && positionMs < it.endMs }
                ?.let { manifest.visual(it.visualId)?.sourceUrl }
                ?.let(::listOf)
                .orEmpty()
        }
    val passage = passageUrls.distinct().singleOrNull()?.takeIf(WebSourceUrl::isSafe)
    val chapterUrl = chapter.sourceUrl?.takeIf(WebSourceUrl::isSafe)
    (passage ?: chapterUrl)?.let { return BookmarkSource(it, false) }
    val courseUrl = listOfNotNull(manifest.originalUrl, manifest.source.url).firstOrNull(WebSourceUrl::isSafe)
    return courseUrl?.let { BookmarkSource(it, true) }
}

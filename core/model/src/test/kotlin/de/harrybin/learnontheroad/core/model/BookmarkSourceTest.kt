package de.harrybin.learnontheroad.core.model

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Test

class BookmarkSourceTest {
    private val root = "https://example.org/course"
    private val first = "https://example.org/unit-one"
    private val second = "https://learn.microsoft.com/en-us/training/modules/example/unit-two"
    private val chapter =
        Chapter(
            "c1",
            "Chapter",
            "chapters/c1.mp3",
            3000,
            segments = listOf(Segment("s1", "First", 0, 1000, first), Segment("s2", "Second", 1000, 2000, second)),
            sourceUrl = "https://example.org/chapter",
        )

    private fun course(ch: Chapter = chapter): Course =
        Course(
            CourseManifest(1, "course", "Course", version = "1", source = Source(root), chapters = listOf(ch)),
            CueSheet(emptyMap()),
        )

    @Test
    fun `timestamp chooses actual passage source and half open boundary`() {
        assertEquals(BookmarkSource(first, false), course().bookmarkSource("c1", 999))
        assertEquals(BookmarkSource(second, false), course().bookmarkSource("c1", 1000))
        assertEquals(BookmarkSource(chapter.sourceUrl!!, false), course().bookmarkSource("c1", 2000))
    }

    @Test
    fun `overlap uses last segment and chapter source covers gaps`() {
        val ch = chapter.copy(segments = listOf(Segment("s1", "First", 0, 2000, first), Segment("s2", "Second", 1000, 2000, second)))
        assertEquals(second, course(ch).bookmarkSource("c1", 1500)?.url)
        assertEquals(ch.sourceUrl, course(ch).bookmarkSource("c1", 2500)?.url)
    }

    @Test
    fun `legacy visual provenance only matches the saved segment or active cue`() {
        val visual =
            Visual("v1", VisualKind.IMAGE, "Source", "visuals/v1.png", "visuals/v1_drive.png", segmentIds = listOf("s1"), sourceUrl = first)
        val old = course(chapter.copy(sourceUrl = null, segments = chapter.segments.map { it.copy(sourceUrl = null) }))
        val c =
            old.copy(
                manifest = old.manifest.copy(visuals = listOf(visual)),
                cues = CueSheet(mapOf("c1" to listOf(Cue("v1", 2200, 2400)))),
            )
        assertEquals(BookmarkSource(first, false), c.bookmarkSource("c1", 500))
        assertEquals(BookmarkSource(root, true), c.bookmarkSource("c1", 1500))
        assertEquals(BookmarkSource(first, false), c.bookmarkSource("c1", 2300))
        assertEquals(BookmarkSource(root, true), c.bookmarkSource("c1", 2400))
    }

    @Test
    fun `legacy course fallback is explicit and absent or unsafe sources are not openable`() {
        val old = course(chapter.copy(sourceUrl = null, segments = emptyList()))
        assertEquals(BookmarkSource(root, true), old.bookmarkSource("c1", 400))
        val unsafe = old.copy(manifest = old.manifest.copy(source = Source("https://"), originalUrl = "javascript:alert(1)"))
        assertNull(unsafe.bookmarkSource("c1", 400))
        assertNull(old.bookmarkSource("missing", 400))
        listOf("file:///tmp/x", "https://user:password@example.org", "https://example.org\\evil", "https://example.org/ bad").forEach {
            assertFalse(WebSourceUrl.isSafe(it))
        }
    }

    @Test
    fun `import rejects unsafe chapter and segment provenance`() {
        listOf("http://example.org/unit", "https://", "https://example.org/<tag>", "https://user@example.org").forEach { url ->
            val invalidChapter = course(chapter.copy(sourceUrl = url)).manifest
            assertEquals(
                "Chapter source must be a plain https URL",
                assertThrows(InvalidPackageException::class.java) { ManifestParser.validate(invalidChapter, CueSheet(emptyMap())) }.message,
            )
            val invalidSegment = course(chapter.copy(segments = listOf(Segment("s1", "First", 0, 1000, url)))).manifest
            assertEquals(
                "Segment source must be a plain https URL",
                assertThrows(InvalidPackageException::class.java) { ManifestParser.validate(invalidSegment, CueSheet(emptyMap())) }.message,
            )
        }
    }

    @Test
    fun `import preserves new provenance and accepts old packages`() {
        val c = course()
        val valid = c.manifest.copy(files = mapOf(chapter.audio to "0".repeat(64)))
        val json = kotlinx.serialization.json.Json
        val imported = ManifestParser.parse(json.encodeToString(CourseManifest.serializer(), valid), """{"chapters":{}}""")
        assertEquals(chapter.sourceUrl, imported.manifest.chapter("c1")?.sourceUrl)
        assertEquals(
            listOf(first, second),
            imported.manifest
                .chapter("c1")
                ?.segments
                ?.map { it.sourceUrl },
        )
        val old = valid.copy(chapters = listOf(chapter.copy(sourceUrl = null, segments = emptyList())))
        val importedOld = ManifestParser.parse(json.encodeToString(CourseManifest.serializer(), old), """{"chapters":{}}""")
        assertEquals(BookmarkSource(root, true), importedOld.bookmarkSource("c1", 100))
    }
}

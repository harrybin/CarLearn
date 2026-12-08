package de.harrybin.learnontheroad.core.model

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.assertThrows
import org.junit.jupiter.params.ParameterizedTest
import org.junit.jupiter.params.provider.ValueSource

class ManifestParserTest {
    private val hash = "a".repeat(64)

    private fun manifest(
        chapters: List<Chapter> =
            listOf(
                Chapter(
                    id = "c1",
                    title = "Grundlagen",
                    audio = "chapters/c1.mp3",
                    durationMs = 10_000,
                    segments = listOf(Segment("s1", "Hallo", 0, 5_000), Segment("s2", "Welt", 5_000, 10_000)),
                    keyTakeaways = listOf("Merksatz"),
                ),
            ),
        visuals: List<Visual> =
            listOf(
                Visual("v1", VisualKind.DIAGRAM, "Ablauf", "visuals/v1.png", "visuals/v1_drive.png", segmentIds = listOf("s1")),
            ),
        files: Map<String, String> =
            mapOf("chapters/c1.mp3" to hash, "visuals/v1.png" to hash, "visuals/v1_drive.png" to hash, "visuals/cover.png" to hash),
        formatVersion: Int = 1,
        title: String = "AB-730",
        sourceUrl: String = "https://learn.microsoft.com/x",
        cover: String? = "visuals/cover.png",
    ) = CourseManifest(
        formatVersion = formatVersion,
        id = "ab730",
        title = title,
        version = "1.0.0",
        source = Source(sourceUrl),
        cover = cover,
        chapters = chapters,
        visuals = visuals,
        files = files,
    )

    private val validCues = CueSheet(mapOf("c1" to listOf(Cue("v1", 0, 5_000))))

    private fun parse(
        m: CourseManifest = manifest(),
        c: CueSheet = validCues,
    ) = ManifestParser.parse(Json.encodeToString(m), Json.encodeToString(c))

    @Test
    fun `parses a valid package`() {
        val course = parse()
        assertEquals("ab730", course.id)
        assertEquals("Grundlagen", course.manifest.chapter("c1")?.title)
        assertNull(course.manifest.chapter("nope"))
        assertEquals("Ablauf", course.manifest.visual("v1")?.title)
        assertNull(course.manifest.visual("nope"))
        assertEquals(1, course.cues.forChapter("c1").size)
        assertTrue(course.cues.forChapter("c2").isEmpty())
    }

    @Test
    fun `ignores unknown keys for forward compatibility`() {
        val m = Json.encodeToString(manifest()).replaceFirst("{", "{\"futureField\":true,")
        assertEquals("ab730", ManifestParser.parse(m, Json.encodeToString(validCues)).id)
    }

    @Test
    fun `reads optional exam code and official title for the display title`() {
        val plain = parse()
        assertEquals(plain.manifest.title, plain.manifest.displayTitle)
        val coded = parse(manifest().copy(title = "GitHub Actions", examCode = "GH-200", officialTitle = "GitHub Actions"))
        assertEquals("GH-200 · GitHub Actions", coded.manifest.displayTitle)
        assertEquals("GitHub Actions", coded.manifest.officialTitle)
    }

    @Test
    fun `rejects invalid exam codes and unsafe official titles`() {
        listOf("gh-200", "GH200", "GH-200 ", "TOOLONG-1", "GH-20000").forEach { code ->
            assertThrows<InvalidPackageException> { parse(manifest().copy(examCode = code)) }
        }
        assertThrows<InvalidPackageException> { parse(manifest().copy(officialTitle = "<b>x</b>")) }
        assertThrows<InvalidPackageException> { parse(manifest().copy(officialTitle = "x".repeat(201))) }
    }

    @Test
    fun `keeps the original url and authoring notes and falls back to the source url`() {
        val plain = parse()
        assertEquals(plain.manifest.source.url, plain.manifest.openableUrl)
        val url = "https://learn.microsoft.com/de-de/credentials/certifications/x/?practice-assessment-type=certification#prepare"
        val course = parse(manifest().copy(originalUrl = url, authoringNotes = "Fokus auf Prüfungsfragen\nkurze Kapitel"))
        assertEquals(url, course.manifest.openableUrl)
        assertEquals("Fokus auf Prüfungsfragen\nkurze Kapitel", course.manifest.authoringNotes)
    }

    @Test
    fun `rejects unsafe original urls and authoring notes`() {
        listOf("http://learn.microsoft.com/x", "javascript:alert(1)", "https://a b", "https://x/\"><", "https://x/" + "a".repeat(2048))
            .forEach { url -> assertThrows<InvalidPackageException> { parse(manifest().copy(originalUrl = url)) } }
        assertThrows<InvalidPackageException> { parse(manifest().copy(authoringNotes = "<script>")) }
        assertThrows<InvalidPackageException> { parse(manifest().copy(authoringNotes = "x".repeat(2001))) }
    }

    @Test
    fun `rejects malformed json`() {
        assertThrows<InvalidPackageException> { ManifestParser.parse("{", "{}") }
        assertThrows<InvalidPackageException> { ManifestParser.parse(Json.encodeToString(manifest()), "[]") }
    }

    @Test
    fun `rejects unsupported format version`() {
        assertThrows<InvalidPackageException> { parse(manifest(formatVersion = 2)) }
    }

    @Test
    fun `rejects html in texts`() {
        assertThrows<InvalidPackageException> { parse(manifest(title = "<script>alert(1)</script>")) }
    }

    @Test
    fun `rejects non https source`() {
        assertThrows<InvalidPackageException> { parse(manifest(sourceUrl = "http://example.com")) }
    }

    @Test
    fun `rejects empty chapters and duplicates`() {
        assertThrows<InvalidPackageException> { parse(manifest(chapters = emptyList()), CueSheet(emptyMap())) }
        val c = manifest().chapters.first()
        assertThrows<InvalidPackageException> { parse(manifest(chapters = listOf(c, c))) }
    }

    @Test
    fun `rejects segment outside chapter duration`() {
        val c = manifest().chapters.first().copy(segments = listOf(Segment("s1", "x", 0, 20_000)))
        assertThrows<InvalidPackageException> { parse(manifest(chapters = listOf(c))) }
    }

    @Test
    fun `rejects visual referencing unknown segment`() {
        val v = manifest().visuals.first().copy(segmentIds = listOf("s99"))
        assertThrows<InvalidPackageException> { parse(manifest(visuals = listOf(v))) }
    }

    @Test
    fun `rejects referenced file missing from files list`() {
        assertThrows<InvalidPackageException> { parse(manifest(files = mapOf("chapters/c1.mp3" to hash))) }
    }

    @Test
    fun `rejects invalid hash`() {
        val files = manifest().files + ("chapters/c1.mp3" to "xyz")
        assertThrows<InvalidPackageException> { parse(manifest(files = files)) }
    }

    @Test
    fun `rejects cues for unknown chapter or visual or bad range`() {
        assertThrows<InvalidPackageException> { parse(c = CueSheet(mapOf("c9" to emptyList()))) }
        assertThrows<InvalidPackageException> { parse(c = CueSheet(mapOf("c1" to listOf(Cue("v9", 0, 1))))) }
        assertThrows<InvalidPackageException> { parse(c = CueSheet(mapOf("c1" to listOf(Cue("v1", 5, 5))))) }
    }

    @ParameterizedTest
    @ValueSource(strings = ["../evil.mp3", "/abs/x.mp3", "chapters/../../x.mp3", "chapters\\x.mp3", "x.exe", "chapters/x.MP3", "c:/x.mp3"])
    fun `rejects unsafe paths`(path: String) {
        assertFalse(ManifestParser.isSafePath(path, setOf("mp3")))
    }

    @Test
    fun `accepts safe nested path`() {
        assertTrue(ManifestParser.isSafePath("chapters/c1.mp3", setOf("mp3")))
    }
}

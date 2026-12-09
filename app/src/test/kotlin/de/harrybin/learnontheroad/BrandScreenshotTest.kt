package de.harrybin.learnontheroad

import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.input.InputMode
import androidx.compose.ui.input.InputModeManager
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.platform.LocalInputModeManager
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.platform.UriHandler
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.isDialog
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performKeyInput
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.pressKey
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.height
import androidx.compose.ui.unit.width
import com.github.takahirom.roborazzi.captureRoboImage
import de.harrybin.learnontheroad.core.data.Bookmark
import de.harrybin.learnontheroad.core.data.ListeningPosition
import de.harrybin.learnontheroad.core.data.ListeningState
import de.harrybin.learnontheroad.core.data.ListeningStore
import de.harrybin.learnontheroad.core.designsystem.LearnOnTheRoadTheme
import de.harrybin.learnontheroad.core.model.Course
import de.harrybin.learnontheroad.core.model.ManifestParser
import de.harrybin.learnontheroad.feature.library.LibraryScreen
import de.harrybin.learnontheroad.feature.player.BookmarksScreen
import de.harrybin.learnontheroad.feature.player.ChapterSnapshotter
import de.harrybin.learnontheroad.feature.player.PlayerActions
import de.harrybin.learnontheroad.feature.player.PlayerScreen
import de.harrybin.learnontheroad.feature.player.PlayerUiState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.BeforeClass
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.nio.file.Files
import java.util.zip.ZipFile

/**
 * Brand screenshots of the real screens with the bundled sample package (dark default and light scheme).
 * Record with `./gradlew :app:recordRoborazziDebug`; images land in `app/src/test/screenshots`.
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [36], qualifiers = "de-w411dp-h891dp-xxhdpi")
class BrandScreenshotTest {
    @get:Rule
    val compose = createComposeRule()

    @Test
    fun libraryDark() = capture("library-dark", dark = true) { Library() }

    @Test
    fun libraryLight() = capture("library-light", dark = false) { Library() }

    @Test
    fun bookmarksListAndAudioAction() {
        val chapter = course.manifest.chapters[1]
        val bookmark = Bookmark(course.id, chapter.id, 12345, 1)
        var played: Bookmark? = null
        compose.setContent {
            LearnOnTheRoadTheme(darkTheme = true) {
                BookmarksScreen(listOf(bookmark), listOf(course), onPlay = { played = it }, onDelete = {}, onBack = {})
            }
        }
        compose.onNodeWithText("0:00:12").assertIsDisplayed()
        compose.onRoot().captureRoboImage("src/test/screenshots/bookmarks-list.png")
        compose.onNodeWithText(chapter.title).performClick()
        compose.onNode(isDialog()).captureRoboImage("src/test/screenshots/bookmarks-actions.png")
        compose.onNodeWithTag("bookmark-play").performClick()
        assertEquals(bookmark, played)
    }

    @Test
    fun bookmarksDeletionPersistsAndLeavesOtherEntryAndProgress() {
        val file = Files.createTempDirectory("bookmark-ui").resolve("listening.json").toFile()
        try {
            val store = ListeningStore(file)
            val chapter = course.manifest.chapters.first()
            val first = store.addBookmark(course.id, chapter.id, 12345)
            val second = store.addBookmark(course.id, chapter.id, 54321)
            store.savePosition(course.id, chapter.id, 7890)
            compose.setContent {
                var bookmarks by remember { mutableStateOf(store.state.value.bookmarks) }
                LearnOnTheRoadTheme {
                    BookmarksScreen(
                        bookmarks,
                        listOf(course),
                        onPlay = {},
                        onDelete = {
                            store.removeBookmark(it)
                            bookmarks = store.state.value.bookmarks
                        },
                        onBack = {},
                    )
                }
            }
            compose.onNodeWithText("0:00:12").assertIsDisplayed()
            compose.onNodeWithText("0:00:54").assertIsDisplayed()
            compose.onNodeWithContentDescription("Lesezeichen in ${chapter.title} bei 0:00:12 löschen").performClick()
            compose.onNodeWithText("0:00:12").assertDoesNotExist()
            assertEquals(listOf(second), ListeningStore(file).state.value.bookmarks)
            assertEquals(7890L, ListeningStore(file).state.value.positionFor(course.id, chapter.id))
            assertTrue(first !in store.state.value.bookmarks)
        } finally {
            file.delete()
            file.parentFile?.delete()
        }
    }

    @Test
    fun bookmarksLegacyFallbackAndBrowserFailureAreExplicit() {
        val chapter =
            course.manifest.chapters
                .first()
                .copy(segments = emptyList(), sourceUrl = null)
        val old = course.copy(manifest = course.manifest.copy(chapters = listOf(chapter), visuals = emptyList()))
        val bookmark = Bookmark(old.id, chapter.id, 12345, 1)
        compose.setContent {
            CompositionLocalProvider(
                LocalUriHandler provides
                    object : UriHandler {
                        override fun openUri(uri: String): Unit = throw android.content.ActivityNotFoundException("No browser")
                    },
            ) {
                LearnOnTheRoadTheme {
                    BookmarksScreen(listOf(bookmark), listOf(old), onPlay = {}, onDelete = {}, onBack = {})
                }
            }
        }
        compose.onNodeWithText(chapter.title).performClick()
        compose.onNodeWithText("Die genaue Kapitelquelle fehlt. Verfügbar ist nur die ursprüngliche Kursseite.").assertIsDisplayed()
        compose.onNodeWithTag("bookmark-source").performClick()
        compose
            .onNodeWithText(
                "Die Quelle konnte nicht geöffnet werden. Bitte einen Browser installieren oder dessen Einstellungen prüfen.",
            ).assertIsDisplayed()
    }

    @Test
    fun bookmarksWithoutSafeSourceKeepAudioAvailable() {
        val chapter =
            course.manifest.chapters
                .first()
                .copy(segments = emptyList(), sourceUrl = null)
        val missing =
            course.copy(
                manifest =
                    course.manifest.copy(
                        chapters = listOf(chapter),
                        visuals = emptyList(),
                        originalUrl = null,
                        source = course.manifest.source.copy(url = "javascript:alert(1)"),
                    ),
            )
        compose.setContent {
            LearnOnTheRoadTheme {
                BookmarksScreen(
                    listOf(Bookmark(missing.id, chapter.id, 12345, 1)),
                    listOf(missing),
                    onPlay = {},
                    onDelete = {},
                    onBack = {},
                )
            }
        }
        compose.onNodeWithText(chapter.title).performClick()
        compose.onNodeWithTag("bookmark-source").assertIsNotEnabled()
        compose.onNodeWithTag("bookmark-play").assertIsEnabled()
        compose.onNodeWithText("Für diese Stelle ist keine sichere Originalquelle verfügbar.").assertIsDisplayed()
    }

    @Test
    fun bookmarksOpenActualPassageSourceInsteadOfCoursePage() {
        val chapter = course.manifest.chapters.first()
        val position = chapter.segments.first().startMs
        val sourceUrl = "https://example.org/original-unit"
        val mapped =
            course.copy(
                manifest =
                    course.manifest.copy(
                        chapters =
                            listOf(
                                chapter.copy(segments = chapter.segments.map { it.copy(sourceUrl = sourceUrl) }),
                            ),
                    ),
            )
        var opened: String? = null
        compose.setContent {
            CompositionLocalProvider(
                LocalUriHandler provides
                    object : UriHandler {
                        override fun openUri(uri: String) {
                            opened = uri
                        }
                    },
            ) {
                LearnOnTheRoadTheme {
                    BookmarksScreen(
                        listOf(Bookmark(mapped.id, chapter.id, position, 1)),
                        listOf(mapped),
                        onPlay = {},
                        onDelete = {},
                        onBack = {},
                    )
                }
            }
        }
        compose.onNodeWithText(chapter.title).performClick()
        compose.onNodeWithTag("bookmark-source").performClick()
        assertEquals(sourceUrl, opened)
    }

    @Test
    fun libraryChaptersToggleAndRestoreWithoutAffectingPlayback() {
        var played: Pair<String, String>? = null
        lateinit var inputModeManager: InputModeManager
        val lastChapter = course.manifest.chapters[1]
        val restoration = StateRestorationTester(compose)
        restoration.setContent {
            inputModeManager = LocalInputModeManager.current
            LearnOnTheRoadTheme(darkTheme = true) {
                LibraryScreen(
                    courses = listOf(course),
                    listening = ListeningState(listOf(ListeningPosition(course.id, lastChapter.id, 1000, updatedAt = 1))),
                    resolveImage = { _, _ -> null },
                    onPlay = { courseId, chapterId -> played = courseId to chapterId },
                    onImport = {},
                )
            }
        }
        val chapter = course.manifest.chapters.first()
        val toggle = compose.onNodeWithTag("chapters-${course.id}")
        toggle.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Eingeklappt"))
        compose.onNodeWithText(chapter.title).assertDoesNotExist()
        compose.onNodeWithTag("continue").performClick()
        assertEquals(course.id to lastChapter.id, played)
        played = null
        compose.runOnIdle { inputModeManager.requestInputMode(InputMode.Keyboard) }
        toggle.performSemanticsAction(SemanticsActions.RequestFocus)
        toggle.assertIsFocused()
        toggle.performKeyInput { pressKey(Key.Enter) }
        toggle.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Ausgeklappt"))
        compose.onNodeWithText(chapter.title).assertIsDisplayed()
        restoration.emulateSavedInstanceStateRestore()
        compose.onNodeWithText(chapter.title).performClick()
        assertEquals(course.id to chapter.id, played)
        toggle.performClick()
        compose.onNodeWithText(chapter.title).assertDoesNotExist()
        assertEquals(course.id to chapter.id, played)
    }

    @Test
    fun libraryChapterListsExpandIndependently() {
        val otherCourse = course.copy(manifest = course.manifest.copy(id = "other", title = "Anderer Kurs"))
        compose.setContent {
            LearnOnTheRoadTheme(darkTheme = true) {
                LibraryScreen(
                    courses = listOf(course, otherCourse),
                    listening = ListeningState(),
                    resolveImage = { _, _ -> null },
                    onPlay = { _, _ -> },
                    onImport = {},
                )
            }
        }
        val firstToggle = compose.onNodeWithTag("chapters-${course.id}")
        val otherToggle = compose.onNodeWithTag("chapters-${otherCourse.id}")
        firstToggle.performClick()
        otherToggle.performScrollTo().assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Eingeklappt"))
        otherToggle.performClick()
        firstToggle.performScrollTo().assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Ausgeklappt"))
        firstToggle.performClick()
        otherToggle.performScrollTo().assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Ausgeklappt"))
    }

    @Test
    fun librarySeventyTwoChaptersStartCollapsed() {
        val largeCourse =
            course.copy(
                manifest =
                    course.manifest.copy(
                        id = "gh100",
                        examCode = "GH-100",
                        title = "GitHub-Verwaltung",
                        chapters =
                            List(72) { index ->
                                course.manifest.chapters.first().copy(
                                    id = "chapter-${index + 1}",
                                    title = "Kapitel ${index + 1}",
                                    durationMs = 180_000,
                                )
                            },
                    ),
            )
        val nextCourse = course.copy(manifest = course.manifest.copy(id = "next", title = "Zweiter Kurs"))
        var played: Pair<String, String>? = null
        val lastChapter = largeCourse.manifest.chapters[35]
        compose.setContent {
            LearnOnTheRoadTheme(darkTheme = true) {
                LibraryScreen(
                    courses = listOf(largeCourse, nextCourse),
                    listening = ListeningState(listOf(ListeningPosition(largeCourse.id, lastChapter.id, 1000, updatedAt = 1))),
                    resolveImage = { _, path -> path?.let { File(unpacked, it) } },
                    onPlay = { courseId, chapterId -> played = courseId to chapterId },
                    onImport = {},
                )
            }
        }
        val toggle = compose.onNodeWithTag("chapters-${largeCourse.id}")
        toggle.assert(SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "Eingeklappt"))
        compose.onNodeWithText("Kapitel 1").assertDoesNotExist()
        compose.onNodeWithText("Kapitel 72").assertDoesNotExist()
        compose.onNodeWithText(nextCourse.manifest.displayTitle).assertIsDisplayed()
        compose.onNodeWithTag("delete-${largeCourse.id}").assertIsDisplayed()
        compose.onNodeWithTag("openOriginal-${largeCourse.id}").assertIsDisplayed()
        compose.waitForIdle()
        Thread.sleep(IMAGE_DECODE_WAIT_MS)
        compose.onRoot().captureRoboImage("src/test/screenshots/library-72-chapters-dark.png")
        compose.onNodeWithTag("continue").performClick()
        assertEquals(largeCourse.id to lastChapter.id, played)
        toggle.performClick()
        compose.onNodeWithText("Kapitel 1").assertIsDisplayed()
        compose.onNodeWithText("Kapitel 72").assertExists()
        toggle.performClick()
        compose.onNodeWithText("Kapitel 1").assertDoesNotExist()
        compose.onNodeWithText("Kapitel 72").assertDoesNotExist()
        compose.onNodeWithText(nextCourse.manifest.displayTitle).assertIsDisplayed()
        assertEquals(largeCourse.id to lastChapter.id, played)
    }

    @Test
    fun libraryExpandedDark() {
        compose.setContent { LearnOnTheRoadTheme(darkTheme = true) { Library() } }
        compose.onNodeWithTag("chapters-${course.id}").performScrollTo().performClick()
        compose.waitForIdle()
        Thread.sleep(IMAGE_DECODE_WAIT_MS)
        compose.onRoot().captureRoboImage("src/test/screenshots/library-expanded-dark.png")
    }

    @Test
    fun playerDark() = capture("player-dark", dark = true) { Player() }

    @Test
    fun playerLight() = capture("player-light", dark = false) { Player() }

    @Test
    fun playerChipLabelsStayOnOneLine() {
        compose.setContent { LearnOnTheRoadTheme(darkTheme = true) { Player() } }
        // At 411 dp the four chips used to squeeze "Nochmal" into a one-letter-wide column.
        val bounds = compose.onNodeWithText("Nochmal").getUnclippedBoundsInRoot()
        assertTrue("label wrapped: $bounds", bounds.height <= 40.dp && bounds.width >= 80.dp)
    }

    @Composable
    private fun Library() {
        val chapter = course.manifest.chapters[1]
        LibraryScreen(
            courses = listOf(course),
            listening = ListeningState(listOf(ListeningPosition(course.id, chapter.id, chapter.durationMs / 3, updatedAt = 1))),
            resolveImage = { _, path -> path?.let { File(unpacked, it) } },
            onPlay = { _, _ -> },
            onImport = {},
        )
    }

    @Composable
    private fun Player() {
        val chapter = course.manifest.chapters.first()
        val position =
            course.cues
                .forChapter(chapter.id)
                .first()
                .startMs + 1_500
        val snapshot = ChapterSnapshotter().snapshot(course, chapter.id, position)
        PlayerScreen(
            state =
                PlayerUiState(
                    connected = true,
                    courseId = course.id,
                    chapterId = chapter.id,
                    snapshot = snapshot,
                    isPlaying = true,
                    positionMs = position,
                    durationMs = chapter.durationMs,
                    hasNext = true,
                ),
            actions = NoActions,
            resolveImage = { path -> path?.let { File(unpacked, it) } },
            onBack = {},
        )
    }

    private fun capture(
        name: String,
        dark: Boolean,
        content: @Composable () -> Unit,
    ) {
        compose.setContent { LearnOnTheRoadTheme(darkTheme = dark) { content() } }
        compose.waitForIdle()
        // FileImage decodes on Dispatchers.IO, which the compose idling resource does not track.
        Thread.sleep(IMAGE_DECODE_WAIT_MS)
        compose.waitForIdle()
        compose.onRoot().captureRoboImage("src/test/screenshots/$name.png")
    }

    private object NoActions : PlayerActions {
        override fun togglePlay() = Unit

        override fun seekBy(deltaMs: Long) = Unit

        override fun seekTo(positionMs: Long) = Unit

        override fun next() = Unit

        override fun previous() = Unit

        override fun cycleSpeed() = Unit

        override fun cycleSleepTimer() = Unit

        override fun bookmark() = Unit

        override fun repeatPassage() = Unit
    }

    companion object {
        private const val IMAGE_DECODE_WAIT_MS = 800L
        private lateinit var course: Course
        private lateinit var unpacked: File

        @JvmStatic
        @BeforeClass
        fun loadSample() {
            unpacked = Files.createTempDirectory("learnontheroad-sample").toFile()
            ZipFile(File("src/main/assets/packages/ab730.clpkg")).use { zip ->
                course = ManifestParser.parse(zip.text("manifest.json"), zip.text("cues.json"))
                zip.entries().asSequence().filter { it.name.endsWith(".png") }.forEach { entry ->
                    val target = File(unpacked, entry.name).apply { parentFile.mkdirs() }
                    zip.getInputStream(entry).use { input -> target.outputStream().use { input.copyTo(it) } }
                }
            }
        }

        private fun ZipFile.text(name: String) = getInputStream(getEntry(name)).bufferedReader().readText()
    }
}

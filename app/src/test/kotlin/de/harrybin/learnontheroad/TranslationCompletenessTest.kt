package de.harrybin.learnontheroad

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/** German (values) is the fallback; every module with UI text must ship an identical English (values-en) key set. */
class TranslationCompletenessTest {
    private val root: File =
        generateSequence(File("").absoluteFile) { it.parentFile }
            .first { File(it, "settings.gradle.kts").isFile }

    private val modules: List<File> =
        root
            .walkTopDown()
            .onEnter { it.name != "build" && !it.name.startsWith(".") && it != File(root, "studio") }
            .filter { it.isDirectory && it.name == "res" && it.parentFile.name == "main" && File(it, "values").isDirectory }
            .filter { entries(File(it, "values")).isNotEmpty() }
            .toList()

    @Test
    fun everyLocalizedModuleIsFound() {
        val names = modules.map { it.relativeTo(root).path.replace('\\', '/') }
        for (expected in listOf("app", "core/data", "core/hermes", "core/playback", "core/studio", "feature/library", "feature/player")) {
            assertTrue("$expected missing in $names", names.any { it.startsWith("$expected/") })
        }
    }

    @Test
    fun germanAndEnglishKeysAndPlaceholdersMatch() {
        for (res in modules) {
            val english = File(res, "values-en")
            assertTrue("${english.path} missing", english.isDirectory)
            val de = entries(File(res, "values"))
            val en = entries(english)
            assertEquals("Keys differ in ${res.path}", de.keys, en.keys)
            for ((key, deTexts) in de) {
                assertEquals(
                    "Placeholders differ for $key in ${res.path}",
                    deTexts.map { it.first to placeholders(it.second) },
                    en.getValue(key).map { it.first to placeholders(it.second) },
                )
            }
        }
    }

    @Test
    fun placeholderParsingIgnoresEscapedPercent() {
        assertEquals(listOf("%1\$s", "%d"), placeholders("100%% von %1\$s und %d"))
    }

    /**
     * Key -> texts across all XML files of a values directory; plurals use one text per quantity, arrays one per item.
     * Non-translatable strings are skipped.
     */
    private fun entries(dir: File): Map<String, List<Pair<String, String>>> {
        val result = linkedMapOf<String, List<Pair<String, String>>>()
        dir
            .listFiles { file -> file.extension == "xml" }
            .orEmpty()
            .sortedBy { it.name }
            .forEach { entries(it, result) }
        return result
    }

    private fun entries(
        file: File,
        result: MutableMap<String, List<Pair<String, String>>>,
    ) {
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file)
        val children = doc.documentElement.childNodes
        for (i in 0 until children.length) {
            val element = children.item(i) as? Element ?: continue
            if (element.getAttribute("translatable") == "false") continue
            val name = element.getAttribute("name")
            result["${element.tagName}:$name"] =
                when (element.tagName) {
                    "string" -> listOf("" to element.textContent)
                    "plurals" ->
                        items(
                            element,
                        ).sortedBy { it.getAttribute("quantity") }.map { it.getAttribute("quantity") to it.textContent }
                    "string-array" -> items(element).mapIndexed { index, item -> "$index" to item.textContent }
                    else -> continue
                }
        }
    }

    private fun items(element: Element): List<Element> {
        val nodes = element.getElementsByTagName("item")
        return (0 until nodes.length).map { nodes.item(it) as Element }
    }

    private fun placeholders(text: String): List<String> =
        PLACEHOLDER
            .findAll(text)
            .map { it.value }
            .filter { it != "%%" }
            .toList()

    private companion object {
        val PLACEHOLDER = Regex("%%|%(\\d+\\$)?[-#+ 0,(]*\\d*(\\.\\d+)?[sdfxc]")
    }
}

package de.harrybin.carlearn.core.hermes

import java.net.URI

/** Languages the Studio pipeline can produce (`de`, `en`). Keep in sync with the plugin's SUPPORTED_LANGUAGES. */
object HermesLanguages {
    val SUPPORTED = linkedMapOf("de" to "Deutsch", "en" to "Englisch")

    private val LOCALE = Regex("^/([a-z]{2,3})-([a-z]{2}|[0-9]{3})(?:/|$)", RegexOption.IGNORE_CASE)

    /**
     * Language evident from a Microsoft Learn URL (`/de-de/...`, `/en-us/...`), or null if the user must choose.
     * Mirrors `carlearn_studio.language.detect_language` so the app preselects the same value Hermes would.
     */
    fun detect(url: String): String? {
        val path = runCatching { URI(url.trim()).path }.getOrNull() ?: return null
        val language =
            LOCALE
                .find(path)
                ?.groupValues
                ?.get(1)
                ?.lowercase() ?: return null
        return language.takeIf { it in SUPPORTED }
    }
}

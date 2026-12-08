package de.harrybin.learnontheroad.core.model

/** Optional "Hinweise zur Erstellung" sent with a course order. Mirrors the Studio/Hermes server-side checks. */
object AuthoringNotes {
    const val MAX_LENGTH = 2000
    private val markup = Regex("<\\s*[a-zA-Z/!?]")
    private val control = Regex("[\\u0000-\\u0008\\u000B-\\u001F\\u007F]")

    /** Returns trimmed notes, `null` when blank; throws [IllegalArgumentException] with a German message. */
    fun normalize(raw: String?): String? {
        val text =
            raw
                ?.replace("\r\n", "\n")
                ?.replace('\r', '\n')
                ?.trim()
                .orEmpty()
        if (text.isEmpty()) return null
        require(text.length <= MAX_LENGTH) { "Hinweise zur Erstellung dürfen höchstens $MAX_LENGTH Zeichen haben" }
        require("<<<" !in text && ">>>" !in text && !markup.containsMatchIn(text) && !control.containsMatchIn(text)) {
            "Hinweise zur Erstellung dürfen kein Markup und keine Steuerzeichen enthalten"
        }
        return text
    }
}

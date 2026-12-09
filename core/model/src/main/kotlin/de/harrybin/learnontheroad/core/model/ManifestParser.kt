package de.harrybin.learnontheroad.core.model

import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/** [uiText], when set, is the localized explanation for the user; [message] stays the technical detail. */
class InvalidPackageException(
    message: String,
    cause: Throwable? = null,
    val uiText: UiText? = null,
) : Exception(message, cause)

/**
 * Parses and validates `manifest.json` and `cues.json`.
 *
 * Package content is untrusted (it originates from crawled web pages and an AI model),
 * so everything is checked strictly before the app uses it.
 */
object ManifestParser {
    const val SUPPORTED_FORMAT_VERSION = 1
    private const val MAX_TEXT_LENGTH = 20_000
    private const val MAX_ID_LENGTH = 64

    private val json =
        Json {
            ignoreUnknownKeys = true
            isLenient = false
        }

    private val idPattern = Regex("^[A-Za-z0-9_-]{1,$MAX_ID_LENGTH}$")
    private val pathPattern = Regex("^[A-Za-z0-9_-]+(/[A-Za-z0-9_.-]+)*\\.[a-z0-9]{2,4}$")
    private val htmlPattern = Regex("<\\s*[a-zA-Z!/?]")
    private val sha256Pattern = Regex("^[0-9a-f]{64}$")
    private val examCodePattern = Regex("^[A-Z]{2,5}-[0-9]{2,4}$")
    private const val MAX_TITLE_LENGTH = 200
    private const val MAX_URL_LENGTH = 2048
    private const val MAX_NOTES_LENGTH = 2000
    private val urlForbidden = Regex("[\\s<>\"'\\\\]")

    val allowedAudioExtensions = setOf("mp3")
    val allowedImageExtensions = setOf("png", "webp", "jpg")

    fun parse(
        manifestJson: String,
        cuesJson: String,
    ): Course {
        val manifest = decode<CourseManifest>(manifestJson, "manifest.json")
        val cues = decode<CueSheet>(cuesJson, "cues.json")
        validate(manifest, cues)
        return Course(manifest, cues)
    }

    private inline fun <reified T> decode(
        text: String,
        name: String,
    ): T =
        try {
            json.decodeFromString<T>(text)
        } catch (e: SerializationException) {
            throw InvalidPackageException("$name is malformed: ${e.message}", e)
        } catch (e: IllegalArgumentException) {
            throw InvalidPackageException("$name is malformed: ${e.message}", e)
        }

    fun validate(
        manifest: CourseManifest,
        cues: CueSheet,
    ) {
        require(manifest.formatVersion == SUPPORTED_FORMAT_VERSION) {
            "Unsupported formatVersion ${manifest.formatVersion}"
        }
        requireId(manifest.id, "course id")
        requireText(manifest.title, "course title", allowBlank = false)
        require(manifest.title.length <= MAX_TITLE_LENGTH) { "Course title is too long" }
        manifest.examCode?.let { require(examCodePattern.matches(it)) { "Invalid exam code" } }
        manifest.officialTitle?.let {
            requireText(it, "official title")
            require(it.length <= MAX_TITLE_LENGTH) { "Official title is too long" }
        }
        manifest.originalUrl?.let {
            require(it.startsWith("https://") && it.length <= MAX_URL_LENGTH && !urlForbidden.containsMatchIn(it)) {
                "Original URL must be a plain https URL"
            }
        }
        manifest.authoringNotes?.let {
            requireText(it, "authoring notes")
            require(it.length <= MAX_NOTES_LENGTH) { "Authoring notes are too long" }
        }
        requireText(manifest.subtitle, "course subtitle")
        require(manifest.source.url.startsWith("https://")) { "Source URL must be https" }
        manifest.cover?.let { requirePath(it, allowedImageExtensions) }
        require(manifest.chapters.isNotEmpty()) { "Package has no chapters" }

        requireUnique(manifest.chapters.map { it.id }, "chapter id")
        requireUnique(manifest.visuals.map { it.id }, "visual id")

        val segmentIds = mutableSetOf<String>()
        manifest.chapters.forEach { chapter ->
            requireId(chapter.id, "chapter id")
            requireText(chapter.title, "chapter title", allowBlank = false)
            chapter.sourceUrl?.let {
                require(WebSourceUrl.isSafe(it) && it.startsWith("https://")) { "Chapter source must be a plain https URL" }
            }
            requirePath(chapter.audio, allowedAudioExtensions)
            require(chapter.durationMs > 0) { "Chapter ${chapter.id} has no duration" }
            chapter.keyTakeaways.forEach { requireText(it, "key takeaway", allowBlank = false) }
            chapter.segments.forEach { segment ->
                segment.sourceUrl?.let {
                    require(WebSourceUrl.isSafe(it) && it.startsWith("https://")) { "Segment source must be a plain https URL" }
                }
                requireId(segment.id, "segment id")
                require(segmentIds.add(segment.id)) { "Duplicate segment id ${segment.id}" }
                requireText(segment.text, "segment text", allowBlank = false)
                requireRange(segment.startMs, segment.endMs, chapter.durationMs, "segment ${segment.id}")
            }
        }

        manifest.visuals.forEach { visual ->
            requireId(visual.id, "visual id")
            requireText(visual.title, "visual title", allowBlank = false)
            requireText(visual.caption, "visual caption")
            requirePath(visual.image, allowedImageExtensions)
            requirePath(visual.drivingImage, allowedImageExtensions)
            visual.sourceUrl?.let { require(it.startsWith("https://")) { "Visual source must be https" } }
            visual.segmentIds.forEach { require(it in segmentIds) { "Visual ${visual.id} references unknown segment $it" } }
        }

        manifest.files.forEach { (path, hash) ->
            if (path != "cues.json") requirePath(path, allowedAudioExtensions + allowedImageExtensions)
            require(sha256Pattern.matches(hash)) { "Invalid SHA-256 for $path" }
        }
        val referenced =
            manifest.chapters.map { it.audio } +
                manifest.visuals.flatMap { listOf(it.image, it.drivingImage) } +
                listOfNotNull(manifest.cover)
        referenced.forEach { require(it in manifest.files) { "File $it is not listed in files" } }

        val visualIds = manifest.visuals.map { it.id }.toSet()
        cues.chapters.forEach { (chapterId, chapterCues) ->
            val chapter =
                manifest.chapter(chapterId)
                    ?: throw InvalidPackageException("cues.json references unknown chapter $chapterId")
            chapterCues.forEach { cue ->
                require(cue.visualId in visualIds) { "Cue references unknown visual ${cue.visualId}" }
                requireRange(cue.startMs, cue.endMs, chapter.durationMs, "cue ${cue.visualId}")
            }
        }
    }

    /** True when [path] is a safe, relative package path with an allowed extension. */
    fun isSafePath(
        path: String,
        allowedExtensions: Set<String>,
    ): Boolean =
        pathPattern.matches(path) &&
            path.split('/').none { it == "." || it == ".." } &&
            path.substringAfterLast('.') in allowedExtensions

    private fun require(
        condition: Boolean,
        message: () -> String,
    ) {
        if (!condition) throw InvalidPackageException(message())
    }

    private fun requireId(
        id: String,
        what: String,
    ) = require(idPattern.matches(id)) { "Invalid $what '$id'" }

    private fun requireText(
        text: String,
        what: String,
        allowBlank: Boolean = true,
    ) {
        require(allowBlank || text.isNotBlank()) { "Empty $what" }
        require(text.length <= MAX_TEXT_LENGTH) { "Too long $what" }
        require(!htmlPattern.containsMatchIn(text)) { "Markup is not allowed in $what" }
    }

    private fun requirePath(
        path: String,
        allowedExtensions: Set<String>,
    ) = require(isSafePath(path, allowedExtensions)) { "Unsafe or unsupported path '$path'" }

    private fun requireUnique(
        ids: List<String>,
        what: String,
    ) {
        val duplicates =
            ids
                .groupingBy { it }
                .eachCount()
                .filterValues { it > 1 }
                .keys
        require(duplicates.isEmpty()) { "Duplicate $what: ${duplicates.joinToString()}" }
    }

    private fun requireRange(
        startMs: Long,
        endMs: Long,
        durationMs: Long,
        what: String,
    ) = require(startMs in 0 until endMs && endMs <= durationMs) { "Invalid time range for $what" }
}

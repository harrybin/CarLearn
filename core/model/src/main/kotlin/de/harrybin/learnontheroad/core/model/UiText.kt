package de.harrybin.learnontheroad.core.model

/**
 * Text shown to the user: either fixed ([Plain], e.g. server or package content) or an Android string
 * resource of the producing module, resolved in the current locale at the UI boundary.
 * Arguments may themselves be [UiText]; they are resolved first.
 */
sealed interface UiText {
    data class Plain(
        val text: String,
    ) : UiText

    data class Res(
        val id: Int,
        val args: List<Any> = emptyList(),
    ) : UiText

    data class Plural(
        val id: Int,
        val count: Int,
        val args: List<Any> = emptyList(),
    ) : UiText

    /** Text for logs and exception messages; resource texts are only known on Android. */
    val logText: String
        get() =
            when (this) {
                is Plain -> text
                is Res -> "res:$id$args"
                is Plural -> "plural:$id($count)$args"
            }

    companion object {
        fun res(
            id: Int,
            vararg args: Any,
        ): UiText = Res(id, args.toList())
    }
}

/** An exception whose text the user sees. */
interface UserFacing {
    val uiText: UiText
}

/** User-facing validation failure, thrown where `require` would throw [IllegalArgumentException]. */
class UserFacingException(
    override val uiText: UiText,
    cause: Throwable? = null,
) : IllegalArgumentException(uiText.logText, cause),
    UserFacing

/** User-facing state failure, thrown where `check`/`error` would throw [IllegalStateException]. */
class UserFacingStateException(
    override val uiText: UiText,
    cause: Throwable? = null,
) : IllegalStateException(uiText.logText, cause),
    UserFacing

/** Like `require`, but the failure text is the string resource [id] with [args]. */
fun requireUser(
    value: Boolean,
    id: Int,
    vararg args: Any,
) {
    if (!value) throw UserFacingException(UiText.Res(id, args.toList()))
}

/** Like `check`, but the failure text is the string resource [id] with [args]. */
fun checkUser(
    value: Boolean,
    id: Int,
    vararg args: Any,
) {
    if (!value) throw UserFacingStateException(UiText.Res(id, args.toList()))
}

/** Like `error`, but the failure text is the string resource [id] with [args]. */
fun userError(
    id: Int,
    vararg args: Any,
): Nothing = throw UserFacingStateException(UiText.Res(id, args.toList()))

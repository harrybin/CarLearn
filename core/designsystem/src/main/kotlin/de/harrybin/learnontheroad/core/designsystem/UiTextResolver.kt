package de.harrybin.learnontheroad.core.designsystem

import android.content.Context
import android.content.res.Resources
import androidx.compose.runtime.Composable
import androidx.compose.ui.platform.LocalResources
import de.harrybin.learnontheroad.core.model.UiText
import de.harrybin.learnontheroad.core.model.UserFacing

/** Resolves this text in the context's current locale. */
fun UiText.resolve(context: Context): String = resolve(context.resources)

/** Resolves this text with [resources] (and therefore their locale). */
fun UiText.resolve(resources: Resources): String =
    when (this) {
        is UiText.Plain -> text
        is UiText.Res -> resources.getString(id, *resolveArgs(args, resources))
        is UiText.Plural -> resources.getQuantityString(id, count, *resolveArgs(args, resources))
    }

private fun resolveArgs(
    args: List<Any>,
    resources: Resources,
): Array<Any> = args.map { if (it is UiText) it.resolve(resources) else it }.toTypedArray()

/** Resolves this text for the current composition; recomposes on locale change. */
@Composable
fun UiText.asString(): String = resolve(LocalResources.current)

/** The user-facing text of this failure, or its plain message, or [fallback] if it has none. */
fun Throwable.toUiText(fallback: UiText): UiText =
    (this as? UserFacing)?.uiText
        ?: message?.takeIf { it.isNotBlank() }?.let { UiText.Plain(it) }
        ?: fallback

package de.harrybin.carlearn.core.designsystem

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** CarLearn brand colors, taken from the harrybin logo (docs/design/README.md). */
object CarLearnColors {
    val Ink = Color(0xFF0C0E16)
    val Black = Color(0xFF06080E)
    val Graphite = Color(0xFF1A1B24)
    val GraphiteRaised = Color(0xFF202129)
    val Slate = Color(0xFF30313D)
    val SlateLight = Color(0xFF3A3B47)
    val Blue = Color(0xFF27BBED)
    val BlueDeep = Color(0xFF0E4A63)
    val BlueInk = Color(0xFF00658F)
    val Cloud = Color(0xFFE8EAF0)
    val Silver = Color(0xFFD7DAE3)
    val Error = Color(0xFFFF6B6B)
}

private val DarkScheme =
    darkColorScheme(
        primary = CarLearnColors.Blue,
        onPrimary = CarLearnColors.Black,
        primaryContainer = CarLearnColors.BlueDeep,
        onPrimaryContainer = Color(0xFFCDEFFC),
        secondary = CarLearnColors.Silver,
        onSecondary = CarLearnColors.Ink,
        secondaryContainer = CarLearnColors.Slate,
        onSecondaryContainer = CarLearnColors.Cloud,
        tertiary = CarLearnColors.Blue,
        onTertiary = CarLearnColors.Black,
        background = CarLearnColors.Ink,
        onBackground = CarLearnColors.Cloud,
        surface = CarLearnColors.Ink,
        onSurface = CarLearnColors.Cloud,
        surfaceVariant = CarLearnColors.Graphite,
        onSurfaceVariant = Color(0xFFA4A7B5),
        surfaceContainerLowest = CarLearnColors.Black,
        surfaceContainerLow = Color(0xFF12131A),
        surfaceContainer = CarLearnColors.Graphite,
        surfaceContainerHigh = CarLearnColors.GraphiteRaised,
        surfaceContainerHighest = CarLearnColors.Slate,
        outline = Color(0xFF5A5C6B),
        outlineVariant = CarLearnColors.SlateLight,
        error = CarLearnColors.Error,
        onError = CarLearnColors.Black,
        errorContainer = Color(0xFF5C1A1A),
        onErrorContainer = Color(0xFFFFDAD6),
    )

private val LightScheme =
    lightColorScheme(
        primary = CarLearnColors.BlueInk,
        onPrimary = Color.White,
        primaryContainer = Color(0xFFCDEFFC),
        onPrimaryContainer = Color(0xFF002A3B),
        secondary = CarLearnColors.SlateLight,
        onSecondary = Color.White,
        secondaryContainer = Color(0xFFE3E4EA),
        onSecondaryContainer = CarLearnColors.Ink,
        tertiary = CarLearnColors.BlueInk,
        onTertiary = Color.White,
        background = Color(0xFFF4F5F8),
        onBackground = CarLearnColors.Ink,
        surface = Color(0xFFF4F5F8),
        onSurface = CarLearnColors.Ink,
        surfaceVariant = Color(0xFFE3E4EA),
        onSurfaceVariant = Color(0xFF45465A),
        surfaceContainerLowest = Color.White,
        surfaceContainerLow = Color(0xFFF0F1F5),
        surfaceContainer = Color(0xFFEAEBF0),
        surfaceContainerHigh = Color(0xFFE3E4EA),
        surfaceContainerHighest = Color(0xFFDCDDE4),
        outline = Color(0xFF767887),
        outlineVariant = Color(0xFFC6C7D0),
        error = Color(0xFFB3261E),
        onError = Color.White,
    )

val AtkinsonHyperlegible =
    FontFamily(
        Font(R.font.atkinson_hyperlegible_regular, FontWeight.Normal),
        Font(R.font.atkinson_hyperlegible_bold, FontWeight.Bold),
    )

private val CarLearnTypography =
    Typography().let { base ->
        fun TextStyle.brand() = copy(fontFamily = AtkinsonHyperlegible)
        Typography(
            displayLarge = base.displayLarge.brand(),
            displayMedium = base.displayMedium.brand(),
            displaySmall = base.displaySmall.brand(),
            headlineLarge = base.headlineLarge.brand().copy(fontWeight = FontWeight.Bold),
            headlineMedium = base.headlineMedium.brand().copy(fontWeight = FontWeight.Bold),
            headlineSmall = base.headlineSmall.brand().copy(fontWeight = FontWeight.Bold),
            titleLarge = base.titleLarge.brand().copy(fontWeight = FontWeight.Bold),
            titleMedium = base.titleMedium.brand().copy(fontWeight = FontWeight.Bold),
            titleSmall = base.titleSmall.brand(),
            bodyLarge = base.bodyLarge.brand().copy(fontSize = 18.sp, lineHeight = 26.sp),
            bodyMedium = base.bodyMedium.brand(),
            bodySmall = base.bodySmall.brand(),
            labelLarge = base.labelLarge.brand().copy(fontWeight = FontWeight.Bold),
            labelMedium = base.labelMedium.brand(),
            labelSmall = base.labelSmall.brand(),
        )
    }

/** Material 3 theme with CarLearn's own scheme; dark by default (car use), no dynamic color. */
@Composable
fun CarLearnTheme(
    darkTheme: Boolean = true,
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkScheme else LightScheme,
        typography = CarLearnTypography,
        content = content,
    )
}

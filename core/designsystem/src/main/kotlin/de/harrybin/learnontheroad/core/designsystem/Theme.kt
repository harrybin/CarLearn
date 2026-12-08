package de.harrybin.learnontheroad.core.designsystem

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

/** LearnOnTheRoad brand colors (docs/design/README.md). */
object LearnOnTheRoadColors {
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
        primary = LearnOnTheRoadColors.Blue,
        onPrimary = LearnOnTheRoadColors.Black,
        primaryContainer = LearnOnTheRoadColors.BlueDeep,
        onPrimaryContainer = Color(0xFFCDEFFC),
        secondary = LearnOnTheRoadColors.Silver,
        onSecondary = LearnOnTheRoadColors.Ink,
        secondaryContainer = LearnOnTheRoadColors.Slate,
        onSecondaryContainer = LearnOnTheRoadColors.Cloud,
        tertiary = LearnOnTheRoadColors.Blue,
        onTertiary = LearnOnTheRoadColors.Black,
        background = LearnOnTheRoadColors.Ink,
        onBackground = LearnOnTheRoadColors.Cloud,
        surface = LearnOnTheRoadColors.Ink,
        onSurface = LearnOnTheRoadColors.Cloud,
        surfaceVariant = LearnOnTheRoadColors.Graphite,
        onSurfaceVariant = Color(0xFFA4A7B5),
        surfaceContainerLowest = LearnOnTheRoadColors.Black,
        surfaceContainerLow = Color(0xFF12131A),
        surfaceContainer = LearnOnTheRoadColors.Graphite,
        surfaceContainerHigh = LearnOnTheRoadColors.GraphiteRaised,
        surfaceContainerHighest = LearnOnTheRoadColors.Slate,
        outline = Color(0xFF5A5C6B),
        outlineVariant = LearnOnTheRoadColors.SlateLight,
        error = LearnOnTheRoadColors.Error,
        onError = LearnOnTheRoadColors.Black,
        errorContainer = Color(0xFF5C1A1A),
        onErrorContainer = Color(0xFFFFDAD6),
    )

private val LightScheme =
    lightColorScheme(
        primary = LearnOnTheRoadColors.BlueInk,
        onPrimary = Color.White,
        primaryContainer = Color(0xFFCDEFFC),
        onPrimaryContainer = Color(0xFF002A3B),
        secondary = LearnOnTheRoadColors.SlateLight,
        onSecondary = Color.White,
        secondaryContainer = Color(0xFFE3E4EA),
        onSecondaryContainer = LearnOnTheRoadColors.Ink,
        tertiary = LearnOnTheRoadColors.BlueInk,
        onTertiary = Color.White,
        background = Color(0xFFF4F5F8),
        onBackground = LearnOnTheRoadColors.Ink,
        surface = Color(0xFFF4F5F8),
        onSurface = LearnOnTheRoadColors.Ink,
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

private val LearnOnTheRoadTypography =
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

/** Material 3 theme with LearnOnTheRoad's own scheme; dark by default, no dynamic color. */
@Composable
fun LearnOnTheRoadTheme(
    darkTheme: Boolean = true,
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkScheme else LightScheme,
        typography = LearnOnTheRoadTypography,
        content = content,
    )
}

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

/** CarLearn brand colors (docs/design/README.md). */
object CarLearnColors {
    val NightBlue = Color(0xFF0E1A2B)
    val NightBlueRaised = Color(0xFF172840)
    val NightBlueHigh = Color(0xFF22385A)
    val Teal = Color(0xFF19C3B1)
    val TealDark = Color(0xFF0B7D72)
    val WarmYellow = Color(0xFFFFC845)
    val Mist = Color(0xFFE8EEF5)
    val Ink = Color(0xFF0B1320)
    val Error = Color(0xFFFF6B6B)
}

private val DarkScheme =
    darkColorScheme(
        primary = CarLearnColors.Teal,
        onPrimary = CarLearnColors.Ink,
        primaryContainer = CarLearnColors.TealDark,
        onPrimaryContainer = Color.White,
        secondary = CarLearnColors.WarmYellow,
        onSecondary = CarLearnColors.Ink,
        secondaryContainer = Color(0xFF4A3B12),
        onSecondaryContainer = CarLearnColors.WarmYellow,
        background = CarLearnColors.NightBlue,
        onBackground = CarLearnColors.Mist,
        surface = CarLearnColors.NightBlue,
        onSurface = CarLearnColors.Mist,
        surfaceVariant = CarLearnColors.NightBlueRaised,
        onSurfaceVariant = Color(0xFFB4C2D3),
        surfaceContainer = CarLearnColors.NightBlueRaised,
        surfaceContainerHigh = CarLearnColors.NightBlueHigh,
        outline = Color(0xFF3B5170),
        error = CarLearnColors.Error,
    )

private val LightScheme =
    lightColorScheme(
        primary = CarLearnColors.TealDark,
        onPrimary = Color.White,
        primaryContainer = Color(0xFFB9F1EA),
        onPrimaryContainer = CarLearnColors.Ink,
        secondary = Color(0xFF8A6400),
        onSecondary = Color.White,
        secondaryContainer = Color(0xFFFFE6A6),
        onSecondaryContainer = CarLearnColors.Ink,
        background = Color(0xFFF6F8FB),
        onBackground = CarLearnColors.Ink,
        surface = Color(0xFFF6F8FB),
        onSurface = CarLearnColors.Ink,
        surfaceVariant = Color(0xFFE3E9F1),
        onSurfaceVariant = Color(0xFF41506A),
        outline = Color(0xFF8394AD),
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
